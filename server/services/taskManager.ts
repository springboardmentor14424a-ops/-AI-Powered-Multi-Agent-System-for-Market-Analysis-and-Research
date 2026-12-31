import crypto from 'node:crypto';
import type {
  AgentName,
  AgentStatus,
  AgentStructuredOutput,
  AnalysisPeriod,
  ConsolidatedReport,
  DataSourceMode,
  Instrument,
  OhlcvBar,
  TaskStatus,
} from '../../src/types/stockpilot.ts';
import {
  executeSupervisorWorkflow,
  type ResearchGraphState,
} from '../agents/supervisorGraph.ts';
import {
  getDatabase,
  type DbTaskRecord,
  type StockPilotDatabase,
} from '../db/database.ts';

export interface LiveTaskSnapshot {
  taskId: string;
  status: TaskStatus;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  errorSummary: string;
  durationMs: number;
  events: Array<{ timestamp: string; message: string }>;
  agentResults: Partial<Record<AgentName, AgentStructuredOutput>>;
  report: ConsolidatedReport | null;
}

type TaskProgressListener = (payload: LiveTaskSnapshot) => void;

export class DurableResearchTaskQueue {
  readonly workerId: string;
  private dbPromise: Promise<StockPilotDatabase>;
  private listeners = new Map<string, Set<TaskProgressListener>>();
  private cancelFlags = new Set<string>();
  private started = false;
  private processing = false;
  private pollTimer: NodeJS.Timeout | null = null;
  private sweeperTimer: NodeJS.Timeout | null = null;
  private readonly leaseSeconds: number;
  private readonly pollIntervalMs: number;

  constructor(options?: {
    db?: StockPilotDatabase;
    workerId?: string;
    leaseSeconds?: number;
    pollIntervalMs?: number;
  }) {
    this.dbPromise = options?.db ? Promise.resolve(options.db) : getDatabase();
    this.workerId = options?.workerId ?? `worker_${crypto.randomUUID().replace(/-/g, '').slice(0, 12)}`;
    this.leaseSeconds = options?.leaseSeconds ?? 30;
    this.pollIntervalMs = options?.pollIntervalMs ?? 2000;
  }

  async start(): Promise<void> {
    if (this.started) return;
    this.started = true;
    const db = await this.dbPromise;
    await db.init();

    // Server restart recovery: requeue orphaned running tasks or finalize already-reported ones
    const recovery = await db.recoverStaleTasks({
      currentWorkerId: this.workerId,
      forceRecoverForeign: true,
    });
    if (
      recovery.requeued.length > 0 ||
      recovery.finalizedFromExistingReport.length > 0 ||
      recovery.failedExhausted.length > 0
    ) {
      console.log('StockPilot worker startup recovery:', JSON.stringify(recovery));
    }

    this.pollTimer = setInterval(() => {
      void this.drainQueue();
    }, this.pollIntervalMs);
    this.sweeperTimer = setInterval(() => {
      void this.recoverAndDrain();
    }, Math.max(5000, this.leaseSeconds * 500));

    // Process any recovered/pending queued tasks immediately
    setImmediate(() => {
      void this.drainQueue();
    });
  }

  stop(): void {
    this.started = false;
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
    if (this.sweeperTimer) {
      clearInterval(this.sweeperTimer);
      this.sweeperTimer = null;
    }
  }

  async recoverAndDrain(): Promise<{
    requeued: string[];
    finalizedFromExistingReport: string[];
    failedExhausted: string[];
  }> {
    const db = await this.dbPromise;
    const result = await db.recoverStaleTasks({ currentWorkerId: this.workerId });
    if (result.requeued.length > 0) {
      void this.drainQueue();
    }
    return result;
  }

  async enqueueTask(params: {
    userId: string;
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
    idempotencyKey?: string;
    customBars?: OhlcvBar[];
    forceRefresh?: boolean;
  }): Promise<{ task: DbTaskRecord; deduplicated: boolean }> {
    const db = await this.dbPromise;
    await db.init();
    const idemKey = params.idempotencyKey?.trim() || crypto.randomUUID();
    const { task, deduplicated } = await db.createOrGetTask({
      userId: params.userId,
      instrument: params.instrument,
      period: params.period,
      dataSourceMode: params.dataSourceMode,
      idempotencyKey: idemKey,
      customBars: params.customBars,
      forceRefresh: params.forceRefresh,
    });

    if (!deduplicated && this.started) {
      setImmediate(() => {
        void this.drainQueue();
      });
    }
    return { task, deduplicated };
  }

  async getTaskSnapshotForUser(taskId: string, userId: string): Promise<LiveTaskSnapshot | null> {
    const db = await this.dbPromise;
    const task = await db.getTaskForUser(taskId, userId);
    if (!task) return null;

    const [events, agentResults, reportRow] = await Promise.all([
      db.listTaskEvents(taskId, 40),
      db.listAgentResults(taskId),
      db.getLatestReportForTaskUser(taskId, userId),
    ]);

    const startedMs = task.startedAt ? Date.parse(task.startedAt) : Date.parse(String(task.createdAt));
    const durationMs = task.durationMs > 0 ? task.durationMs : Math.max(0, Date.now() - startedMs);

    return {
      taskId: task.id,
      status: task.status,
      agentStatuses: task.agentStatuses,
      errorSummary: task.errorSummary,
      durationMs,
      events: events.map((e) => ({ timestamp: e.createdAt, message: e.message })),
      agentResults,
      report: reportRow?.reportData ?? null,
    };
  }

  async cancelTaskForUser(taskId: string, userId: string): Promise<DbTaskRecord | null> {
    const db = await this.dbPromise;
    const updated = await db.requestTaskCancellation(taskId, userId);
    if (!updated) return null;
    this.cancelFlags.add(taskId);
    await this.notifyListeners(taskId, userId);
    return updated;
  }

  async subscribeToTask(
    taskId: string,
    userId: string,
    listener: TaskProgressListener,
  ): Promise<(() => void) | null> {
    const db = await this.dbPromise;
    const task = await db.getTaskForUser(taskId, userId);
    if (!task) return null;

    let set = this.listeners.get(taskId);
    if (!set) {
      set = new Set();
      this.listeners.set(taskId, set);
    }
    set.add(listener);
    return () => {
      const current = this.listeners.get(taskId);
      if (current) {
        current.delete(listener);
        if (current.size === 0) this.listeners.delete(taskId);
      }
    };
  }

  private async notifyListeners(taskId: string, userId: string): Promise<void> {
    const set = this.listeners.get(taskId);
    if (!set || set.size === 0) return;
    const snapshot = await this.getTaskSnapshotForUser(taskId, userId);
    if (!snapshot) return;
    for (const listener of set) {
      listener(snapshot);
    }
  }

  async drainQueue(): Promise<void> {
    if (this.processing) return;
    this.processing = true;
    try {
      while (this.started) {
        const processed = await this.processSingleClaimedTask();
        if (!processed) break;
      }
    } finally {
      this.processing = false;
    }
  }

  /**
   * Claims and executes at most one queued task synchronously (useful both inside
   * the worker loop and directly inside deterministic integration tests).
   */
  async processSingleClaimedTask(): Promise<boolean> {
    const db = await this.dbPromise;
    const claimed = await db.claimNextEligibleTask(this.workerId, this.leaseSeconds);
    if (!claimed) return false;

    const existingReport = await db.getLatestReportForTaskInternal(claimed.id);
    if (existingReport) {
      const terminalStatus: TaskStatus = existingReport.status === 'final' ? 'completed' : 'partial';
      await db.finalizeTaskStatus({
        taskId: claimed.id,
        status: terminalStatus,
        agentStatuses: {
          fundamental: 'completed',
          technical: 'completed',
          news: 'completed',
          risk: 'completed',
          report: 'completed',
        },
        errorSummary: '',
        durationMs: claimed.durationMs,
      });
      await this.notifyListeners(claimed.id, claimed.userId);
      return true;
    }

    const startedAtMs = Date.now();
    const initialState: ResearchGraphState = {
      taskId: claimed.id,
      userId: claimed.userId,
      instrument: {
        ticker: claimed.ticker,
        companyName: claimed.companyName,
        exchange: claimed.exchange,
        providerSymbol: claimed.providerSymbol,
        currency: claimed.currency,
        provider: claimed.dataSourceMode === 'demo' ? 'stockpilot-offline-demo' : 'yahoo-finance',
      },
      period: claimed.period,
      dataSourceMode: claimed.dataSourceMode,
      customBars: claimed.customBars,
      forceRefresh: claimed.forceRefresh,
      status: 'running',
      agentStatuses: claimed.agentStatuses,
      bars: [],
      newsItems: [],
      newsProvider: 'pending',
      newsWarnings: [],
      agentResults: {},
      conflicts: [],
      retryCounts: {},
      errorSummary: '',
      startedAtMs,
    };

    const heartbeatMs = Math.max(2000, Math.floor((this.leaseSeconds * 1000) / 3));
    const heartbeatTimer = setInterval(() => {
      void db.renewTaskLease(claimed.id, this.workerId, this.leaseSeconds);
    }, heartbeatMs);

    try {
      let progressWriteChain = Promise.resolve();
      const finalState = await executeSupervisorWorkflow({
        initialState,
        isCancelled: () => this.cancelFlags.has(claimed.id),
        onProgress: (updatedState, message) => {
          progressWriteChain = progressWriteChain
            .then(async () => {
              await db.updateTaskProgress(claimed.id, updatedState.agentStatuses, message);
              await this.notifyListeners(claimed.id, claimed.userId);
            })
            .catch(() => {
              // Ignore transient listener/event write errors mid-step
            });
        },
      });
      await progressWriteChain;

      const latestFromDb = await db.getTaskByIdInternal(claimed.id);
      if (this.cancelFlags.has(claimed.id) || latestFromDb?.status === 'cancelled' || finalState.status === 'cancelled') {
        await db.finalizeTaskStatus({
          taskId: claimed.id,
          status: 'cancelled',
          agentStatuses: finalState.agentStatuses,
          errorSummary: 'Task cancelled by user.',
          durationMs: Date.now() - startedAtMs,
        });
        await this.notifyListeners(claimed.id, claimed.userId);
        return true;
      }

      // Persist validated data snapshot metadata
      if (finalState.validation) {
        const snapshotHash = crypto
          .createHash('sha256')
          .update(JSON.stringify(finalState.bars.map((b) => [b.date, b.close, b.volume])))
          .digest('hex')
          .slice(0, 24);
        await db.saveDataSnapshot({
          taskId: claimed.id,
          instrumentId: claimed.instrumentId,
          provider: finalState.validation.provider,
          retrievedAt: finalState.validation.retrievedAt,
          dataType: 'ohlcv',
          currency: finalState.instrument.currency,
          interval: '1d',
          dateRange: `${finalState.validation.dateFrom}..${finalState.validation.dateTo}`,
          adjustedBasis: finalState.validation.priceBasis,
          storageHash: snapshotHash,
          validationSummary: finalState.validation,
        });
      }

      // Persist each specialist agent output independently
      const agentNames: AgentName[] = ['fundamental', 'technical', 'news', 'risk'];
      for (const name of agentNames) {
        const res = finalState.agentResults[name];
        if (res) {
          await db.saveAgentResult(claimed.id, res);
        }
      }

      // Persist sources and versioned report BEFORE marking task completed/partial
      if (finalState.report) {
        await db.replaceSourceDocuments(claimed.id, finalState.report.sources);
        await db.saveReportVersion(finalState.report);
      } else if (finalState.status === 'completed' || finalState.status === 'partial') {
        throw new Error('Report persistence invariant failed: workflow returned completed status without report payload.');
      }

      const terminalStatus: TaskStatus =
        finalState.status === 'completed' || finalState.status === 'partial'
          ? finalState.status
          : 'failed';

      await db.finalizeTaskStatus({
        taskId: claimed.id,
        status: terminalStatus,
        agentStatuses: finalState.agentStatuses,
        errorSummary: finalState.errorSummary,
        durationMs: Date.now() - startedAtMs,
        errorCategory: terminalStatus === 'failed' ? 'workflow_failed' : null,
      });

      await this.notifyListeners(claimed.id, claimed.userId);
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unexpected background worker failure.';
      await db.finalizeTaskStatus({
        taskId: claimed.id,
        status: 'failed',
        agentStatuses: initialState.agentStatuses,
        errorSummary: msg,
        durationMs: Date.now() - startedAtMs,
        errorCategory: 'worker_exception',
      });
      await this.notifyListeners(claimed.id, claimed.userId);
      return true;
    } finally {
      clearInterval(heartbeatTimer);
      this.cancelFlags.delete(claimed.id);
    }
  }
}

let defaultQueue: DurableResearchTaskQueue | null = null;

export async function getTaskQueue(): Promise<DurableResearchTaskQueue> {
  if (!defaultQueue) {
    defaultQueue = new DurableResearchTaskQueue();
    await defaultQueue.start();
  }
  return defaultQueue;
}
