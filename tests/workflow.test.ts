import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { executeSupervisorWorkflow, type ResearchGraphState } from '../server/agents/supervisorGraph.ts';
import { StockPilotDatabase } from '../server/db/database.ts';
import { createRequireAuth, type AuthRequest } from '../server/middleware/auth.ts';
import { DurableResearchTaskQueue } from '../server/services/taskManager.ts';
import type { Instrument, OhlcvBar } from '../src/types/stockpilot.ts';
import { buildReportMarkdown } from '../src/utils/reportExport.ts';

const DEMO_INSTRUMENT: Instrument = {
  ticker: 'RELIANCE',
  companyName: 'Reliance Industries Limited',
  exchange: 'NSE',
  providerSymbol: 'RELIANCE.NS',
  currency: 'INR',
  sector: 'Energy & Digital Services',
  industry: 'Integrated Oil, Telecom & Retail',
  provider: 'canonical-catalog',
};

function makeBaseState(overrides?: Partial<ResearchGraphState>): ResearchGraphState {
  return {
    taskId: 'task_test_001',
    userId: 'user_test_123',
    instrument: { ...DEMO_INSTRUMENT },
    period: '1Y',
    dataSourceMode: 'demo',
    status: 'queued',
    agentStatuses: {
      fundamental: 'pending',
      technical: 'pending',
      news: 'pending',
      risk: 'pending',
      report: 'pending',
    },
    bars: [],
    newsItems: [],
    newsProvider: '',
    newsWarnings: [],
    agentResults: {},
    conflicts: [],
    retryCounts: {},
    errorSummary: '',
    startedAtMs: Date.now(),
    ...overrides,
  };
}

describe('Supervisor Graph Multi-Agent Workflow', () => {
  it('completes end-to-end Offline Demo workflow and builds a full ConsolidatedReport with Markdown export fidelity', async () => {
    const progressMessages: string[] = [];
    const finalState = await executeSupervisorWorkflow({
      initialState: makeBaseState(),
      isCancelled: () => false,
      onProgress: (_st, msg) => progressMessages.push(msg),
    });

    expect(finalState.status).toBe('completed');
    expect(finalState.agentStatuses.fundamental).toBe('completed');
    expect(finalState.agentStatuses.technical).toBe('completed');
    expect(finalState.agentStatuses.news).toBe('completed');
    expect(finalState.agentStatuses.risk).toBe('completed');
    expect(finalState.agentStatuses.report).toBe('completed');
    expect(finalState.report).toBeDefined();

    const report = finalState.report!;
    expect(report.status).toBe('final');
    expect(report.priceSeries.length).toBeGreaterThan(200);
    expect(report.sources.length).toBeGreaterThan(2);
    expect(report.technicalSection.mlBaseline?.status).toBe('executed');
    expect(progressMessages.length).toBeGreaterThan(2);

    const markdown = buildReportMarkdown(report);
    expect(markdown).toContain(report.taskId);
    expect(markdown).toContain('Reliance Industries Limited');
    expect(markdown).toContain('source_fact');
    expect(markdown).toContain('calculated_metric');
    expect(markdown).toContain(report.disclaimer);
  });

  it('produces an explicit partial report when CSV/Excel import omits fundamentals and news without fabricating data', async () => {
    const customBars: OhlcvBar[] = Array.from({ length: 40 }, (_, i) => {
      const d = new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10);
      const close = 100 + i * 0.5;
      return {
        date: d,
        open: close - 0.5,
        high: close + 1,
        low: close - 1,
        close,
        volume: 50000 + i * 100,
      };
    });

    const finalState = await executeSupervisorWorkflow({
      initialState: makeBaseState({
        taskId: 'task_csv_001',
        dataSourceMode: 'csv_import',
        customBars,
      }),
      isCancelled: () => false,
      onProgress: () => {},
    });

    expect(finalState.status).toBe('partial');
    expect(finalState.agentStatuses.technical).toBe('completed');
    expect(finalState.agentStatuses.risk).toBe('completed');
    expect(finalState.agentStatuses.fundamental).toBe('unavailable');
    expect(finalState.agentStatuses.news).toBe('unavailable');
    expect(finalState.report?.status).toBe('partial');
    expect(finalState.report?.missingInformation.length).toBeGreaterThan(0);
    expect(finalState.conflicts.some((c) => c.id === 'conflict-coverage-gap')).toBe(true);
  });

  it('fails gracefully when CSV import contains insufficient price bars', async () => {
    const finalState = await executeSupervisorWorkflow({
      initialState: makeBaseState({
        taskId: 'task_bad_csv',
        dataSourceMode: 'csv_import',
        customBars: [{ date: '2026-01-01', open: 10, high: 11, low: 9, close: 10.5, volume: 100 }],
      }),
      isCancelled: () => false,
      onProgress: () => {},
    });

    expect(finalState.status).toBe('failed');
    expect(finalState.report).toBeUndefined();
    expect(finalState.errorSummary).toContain('fewer than 2');
  });

  it('respects cooperative task cancellation', async () => {
    const finalState = await executeSupervisorWorkflow({
      initialState: makeBaseState({ taskId: 'task_cancel_001' }),
      isCancelled: () => true,
      onProgress: () => {},
    });

    expect(finalState.status).toBe('cancelled');
    expect(finalState.report).toBeUndefined();
  });
});

describe('Durable Task Queue Idempotency & Auth Middleware', () => {
  const tempDirs: string[] = [];

  afterEach(() => {
    for (const dir of tempDirs.splice(0, tempDirs.length)) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('deduplicates repeated task creation with same user and idempotencyKey and isolates access across users', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sp-wf-'));
    tempDirs.push(dir);
    const db = new StockPilotDatabase({ sqlitePath: path.join(dir, 'test.db') });
    await db.init();
    await db.createUser({
      userId: 'user_alpha',
      fullName: 'Alpha User',
      normalizedEmail: 'alpha@example.com',
      passwordHash: 'scrypt$salt$hash',
    });
    await db.createUser({
      userId: 'user_beta',
      fullName: 'Beta User',
      normalizedEmail: 'beta@example.com',
      passwordHash: 'scrypt$salt$hash',
    });

    const queue = new DurableResearchTaskQueue({ db, workerId: 'wf_test_worker' });

    const first = await queue.enqueueTask({
      userId: 'user_alpha',
      instrument: { ...DEMO_INSTRUMENT },
      period: '3M',
      dataSourceMode: 'demo',
      idempotencyKey: 'idem-key-123',
    });
    const duplicate = await queue.enqueueTask({
      userId: 'user_alpha',
      instrument: { ...DEMO_INSTRUMENT },
      period: '3M',
      dataSourceMode: 'demo',
      idempotencyKey: 'idem-key-123',
    });

    expect(first.deduplicated).toBe(false);
    expect(duplicate.deduplicated).toBe(true);
    expect(duplicate.task.id).toBe(first.task.id);

    expect(await queue.getTaskSnapshotForUser(first.task.id, 'user_alpha')).not.toBeNull();
    expect(await queue.getTaskSnapshotForUser(first.task.id, 'user_beta')).toBeNull();
    expect(await queue.cancelTaskForUser(first.task.id, 'user_beta')).toBeNull();

    const cancelled = await queue.cancelTaskForUser(first.task.id, 'user_alpha');
    expect(cancelled?.status).toBe('cancelled');
    await db.close();
  });

  it('rejects unauthenticated or malformed Bearer tokens in requireAuth middleware', async () => {
    let statusCode = 0;
    let bodyPayload: unknown = null;
    let nextCalled = false;

    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sp-auth-'));
    tempDirs.push(dir);
    const db = new StockPilotDatabase({ sqlitePath: path.join(dir, 'test.db') });
    await db.init();
    const requireAuth = createRequireAuth(async () => db);

    const fakeRes = {
      status(code: number) {
        statusCode = code;
        return this;
      },
      json(payload: unknown) {
        bodyPayload = payload;
        return this;
      },
    };

    await requireAuth(
      { headers: {}, method: 'GET' } as AuthRequest,
      fakeRes as unknown as Parameters<typeof requireAuth>[1],
      () => {
        nextCalled = true;
      },
    );

    expect(nextCalled).toBe(false);
    expect(statusCode).toBe(401);
    expect(bodyPayload).toEqual({ error: 'Unauthorized: Authentication required.' });
    await db.close();
  });
});
