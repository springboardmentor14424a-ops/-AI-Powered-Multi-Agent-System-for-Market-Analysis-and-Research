import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bookmark,
  CandlestickChart,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  Upload,
  X,
} from 'lucide-react';
import { AuthScreen } from './components/AuthScreen.tsx';
import { DashboardView } from './components/DashboardView.tsx';
import { ErrorBoundary } from './components/ErrorBoundary.tsx';
import { HistoryView } from './components/HistoryView.tsx';
import { MarketHistoryView } from './components/MarketHistoryView.tsx';
import { FinancialStatementsView } from './components/FinancialStatementsView.tsx';
import { ImportDataView } from './components/ImportDataView.tsx';
import { PreferencesView } from './components/PreferencesView.tsx';
import { ResearchWorkspaceView } from './components/ResearchWorkspaceView.tsx';
import { WatchlistView } from './components/WatchlistView.tsx';
import {
  addWatchlistApi,
  authFetch,
  createResearchTaskApi,
  deleteDatasetApi,
  deleteHistoryTaskApi,
  fetchCurrentUser,
  fetchTaskSnapshotApi,
  listDatasetsApi,
  listHistoryApi,
  listWatchlistApi,
  loadTaskReportApi,
  logoutSession,
  removeWatchlistApi,
  saveDatasetApi,
  type TaskSnapshotPayload,
  updatePreferencesApi,
} from './lib/apiClient.ts';
import type {
  AgentName,
  AgentStatus,
  AnalysisPeriod,
  ConsolidatedReport,
  DataSourceMode,
  ImportedDatasetRecord,
  Instrument,
  ResearchTaskRecord,
  TaskStatus,
  UserProfile,
  WatchlistItem,
} from './types/stockpilot.ts';

type NavTab = 'dashboard' | 'workspace' | 'history' | 'watchlist' | 'market-history' | 'financial-statements' | 'import' | 'preferences';

const INITIAL_AGENT_STATUSES: Record<AgentName | 'report', AgentStatus> = {
  fundamental: 'pending',
  technical: 'pending',
  news: 'pending',
  risk: 'pending',
  report: 'pending',
};

function AppShell() {
  const [authReady, setAuthReady] = useState(false);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [history, setHistory] = useState<ResearchTaskRecord[]>([]);
  const [datasets, setDatasets] = useState<ImportedDatasetRecord[]>([]);
  const [dataLoading, setDataLoading] = useState(false);
  const [toast, setToast] = useState<{ type: 'info' | 'error'; text: string } | null>(null);

  // Active Research Execution State
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [taskStatus, setTaskStatus] = useState<TaskStatus | null>(null);
  const [agentStatuses, setAgentStatuses] =
    useState<Record<AgentName | 'report', AgentStatus>>(INITIAL_AGENT_STATUSES);
  const [taskEvents, setTaskEvents] = useState<Array<{ timestamp: string; message: string }>>([]);
  const [taskError, setTaskError] = useState('');
  const [activeReport, setActiveReport] = useState<ConsolidatedReport | null>(null);

  const showToast = useCallback((type: 'info' | 'error', text: string) => {
    setToast({ type, text });
    setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 4500);
  }, []);

  const loadWorkspaceData = useCallback(async (userProfile: UserProfile) => {
    setDataLoading(true);
    try {
      setProfile(userProfile);
      document.documentElement.classList.toggle('dark', userProfile.theme === 'dark');

      const [wl, hist, ds] = await Promise.all([
        listWatchlistApi(),
        listHistoryApi(),
        listDatasetsApi(),
      ]);
      setWatchlist(wl);
      setHistory(hist);
      setDatasets(ds);
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : 'Unable to load workspace data.');
    } finally {
      setDataLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    let active = true;
    void (async () => {
      const me = await fetchCurrentUser();
      if (!active) return;
      if (me) {
        await loadWorkspaceData(me);
      }
      if (active) setAuthReady(true);
    })();
    return () => {
      active = false;
    };
  }, [loadWorkspaceData]);

  const handleSignOut = async () => {
    await logoutSession();
    setProfile(null);
    setWatchlist([]);
    setHistory([]);
    setDatasets([]);
    setActiveReport(null);
    setActiveTaskId(null);
    document.documentElement.classList.remove('dark');
  };

  const handleToggleTheme = async () => {
    if (!profile) return;
    const nextTheme = profile.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.classList.toggle('dark', nextTheme === 'dark');
    setProfile({ ...profile, theme: nextTheme });
    try {
      const updated = await updatePreferencesApi({
        fullName: profile.fullName,
        preferredMarket: profile.preferredMarket,
        defaultPeriod: profile.defaultPeriod,
        theme: nextTheme,
      });
      setProfile(updated);
    } catch {
      showToast('error', 'Failed to persist theme preference.');
    }
  };

  const monitorTaskProgress = useCallback(
    async (taskId: string) => {
      let finalized = false;
      const applySnapshot = async (payload: TaskSnapshotPayload) => {
        setTaskStatus(payload.status);
        setAgentStatuses(payload.agentStatuses);
        setTaskEvents(payload.events ?? []);
        if (payload.errorSummary) setTaskError(payload.errorSummary);
        if (payload.report) setActiveReport(payload.report);

        if (!finalized && ['completed', 'partial', 'failed', 'cancelled'].includes(payload.status)) {
          finalized = true;
          const refreshedHistory = await listHistoryApi();
          setHistory(refreshedHistory);
        }
      };

      // Stream live progress via authenticated SSE (cookie + Bearer header)
      try {
        const streamResp = await authFetch(`/api/v1/research-tasks/${encodeURIComponent(taskId)}/stream`, {
          headers: { Accept: 'text/event-stream' },
        });
        if (streamResp.ok && streamResp.body) {
          const reader = streamResp.body.getReader();
          const decoder = new TextDecoder();
          let buffer = '';
          while (!finalized) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const blocks = buffer.split('\n\n');
            buffer = blocks.pop() ?? '';
            for (const block of blocks) {
              const dataLine = block
                .split('\n')
                .find((l) => l.startsWith('data: '));
              if (!dataLine) continue;
              const parsedPayload = JSON.parse(dataLine.slice(6)) as TaskSnapshotPayload;
              await applySnapshot(parsedPayload);
            }
          }
        }
      } catch {
        // Fall through to bounded polling recovery if stream drops
      }

      // Polling fallback if stream closed prior to terminal status
      for (let pollAttempt = 0; !finalized && pollAttempt < 45; pollAttempt += 1) {
        await new Promise((r) => setTimeout(r, 1500));
        const pollPayload = await fetchTaskSnapshotApi(taskId);
        await applySnapshot(pollPayload);
      }
    },
    [],
  );

  const handleStartResearch = async (params: {
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
    dataset?: ImportedDatasetRecord;
  }) => {
    if (!profile) return;
    setActiveTab('workspace');
    setActiveReport(null);
    setTaskError('');
    setTaskEvents([]);
    setTaskStatus('queued');
    setAgentStatuses({ ...INITIAL_AGENT_STATUSES });

    const idempotencyKey = `${profile.uid}_${params.instrument.exchange}_${params.instrument.ticker}_${params.period}_${Date.now()}`;

    try {
      const created = await createResearchTaskApi({
        instrument: params.instrument,
        period: params.period,
        dataSourceMode: params.dataSourceMode,
        idempotencyKey,
        customBars: params.dataset?.rows,
      });

      setActiveTaskId(created.taskId);
      setTaskStatus(created.status);
      setAgentStatuses(created.agentStatuses);

      // Immediately refresh history so queued/running task appears in workspace history even if user leaves tab
      void listHistoryApi().then(setHistory).catch(() => {});

      await monitorTaskProgress(created.taskId);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to start research workflow.';
      setTaskStatus('failed');
      setTaskError(msg);
      showToast('error', msg);
    }
  };

  const handleCancelActiveTask = async () => {
    if (!activeTaskId) return;
    try {
      await authFetch(`/api/v1/research-tasks/${encodeURIComponent(activeTaskId)}/cancel`, {
        method: 'POST',
      });
      showToast('info', 'Cancellation requested.');
    } catch {
      showToast('error', 'Failed to cancel active task.');
    }
  };

  const handleOpenSavedReport = async (taskId: string) => {
    setActiveTab('workspace');
    setActiveTaskId(taskId);
    setTaskError('');
    setTaskEvents([]);
    try {
      const snap = await fetchTaskSnapshotApi(taskId);
      setTaskStatus(snap.status);
      setAgentStatuses(snap.agentStatuses);
      setTaskEvents(snap.events ?? []);
      setTaskError(snap.errorSummary ?? '');
      if (snap.report) {
        setActiveReport(snap.report);
      } else if (snap.status === 'queued' || snap.status === 'running') {
        setActiveReport(null);
        void monitorTaskProgress(taskId);
      } else {
        const persisted = await loadTaskReportApi(taskId);
        if (persisted) {
          setActiveReport(persisted);
        } else {
          setActiveReport(null);
          if (!snap.errorSummary) {
            setTaskError('Report data could not be loaded for this task.');
          }
        }
      }
    } catch (err) {
      setActiveReport(null);
      setTaskError(err instanceof Error ? err.message : 'Unable to load saved report.');
    }
  };

  if (!authReady) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 text-sm text-slate-500">
        Initializing StockPilot workspace...
      </div>
    );
  }

  if (!profile) {
    return <AuthScreen onAuthenticated={(p) => void loadWorkspaceData(p)} />;
  }

  const navItems: Array<{ id: NavTab; label: string; icon: React.ReactNode }> = [
    { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'workspace', label: 'Research Report', icon: <Activity className="w-4 h-4" /> },
    { id: 'history', label: 'History', icon: <History className="w-4 h-4" /> },
    { id: 'watchlist', label: 'Watchlist', icon: <Bookmark className="w-4 h-4" /> },
    { id: 'market-history', label: 'Market History', icon: <CandlestickChart className="w-4 h-4" /> },
    { id: 'financial-statements', label: 'Financial Statements', icon: <FileSpreadsheet className="w-4 h-4" /> },
    { id: 'import', label: 'Import Data', icon: <Upload className="w-4 h-4" /> },
    { id: 'preferences', label: 'Preferences', icon: <Settings className="w-4 h-4" /> },
  ];

  const tabTitles: Record<NavTab, string> = {
    dashboard: 'Workspace / Dashboard',
    workspace: 'Workspace / Active Research',
    history: 'Workspace / Research History',
    watchlist: 'Workspace / Saved Watchlist',
    'market-history': 'Workspace / Historical Market Data',
    'financial-statements': 'Workspace / Financial Statements',
    import: 'Workspace / CSV & Excel Import',
    preferences: 'Workspace / Preferences',
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex">
      {/* Sidebar Navigation */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col transition-transform lg:static lg:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <span className="font-display text-lg font-bold tracking-tight text-slate-900 dark:text-slate-100 whitespace-nowrap">
            StockPilot
          </span>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="lg:hidden p-1.5 text-slate-500"
            aria-label="Close navigation"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setActiveTab(item.id);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 text-sm font-medium rounded-lg transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-teal-50 dark:bg-teal-950/50 text-teal-800 dark:text-teal-300'
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-200 dark:border-slate-800 space-y-3">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
              {profile.fullName}
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
              {profile.email}
            </div>
          </div>

          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => void handleToggleTheme()}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded-md hover:bg-slate-50 dark:hover:bg-slate-800 whitespace-nowrap"
            >
              {profile.theme === 'dark' ? (
                <>
                  <Sun className="w-3.5 h-3.5" />
                  <span>Light</span>
                </>
              ) : (
                <>
                  <Moon className="w-3.5 h-3.5" />
                  <span>Dark</span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => void handleSignOut()}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded-md hover:bg-slate-50 dark:hover:bg-slate-800 whitespace-nowrap"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 px-6 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-8">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-1.5 text-slate-600 dark:text-slate-300"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-sm font-medium text-slate-700 dark:text-slate-300 truncate">
              {tabTitles[activeTab]}
            </span>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={() => setActiveTab('dashboard')}
              className="px-4 py-2 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              New Research
            </button>
          </div>
        </header>

        <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-6">
          {toast && (
            <div
              role="status"
              className={`mb-5 p-3.5 text-xs rounded-lg border ${
                toast.type === 'error'
                  ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-300'
                  : 'bg-teal-50 dark:bg-teal-950/40 border-teal-200 dark:border-teal-900 text-teal-800 dark:text-teal-300'
              }`}
            >
              {toast.text}
            </div>
          )}

          {activeTab === 'dashboard' && (
            <DashboardView
              profile={profile}
              watchlist={watchlist}
              history={history}
              datasets={datasets}
              onStartResearch={handleStartResearch}
              onAddToWatchlist={async (inst) => {
                const item = await addWatchlistApi(inst);
                setWatchlist((prev) =>
                  prev.some((p) => p.id === item.id) ? prev : [item, ...prev],
                );
                showToast('info', `Saved ${inst.exchange}:${inst.ticker} to watchlist.`);
              }}
              onOpenReport={handleOpenSavedReport}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === 'workspace' && (
            <ResearchWorkspaceView
              activeTaskId={activeTaskId}
              taskStatus={taskStatus}
              agentStatuses={agentStatuses}
              events={taskEvents}
              errorSummary={taskError}
              report={activeReport}
              onCancelTask={handleCancelActiveTask}
              onBackToDashboard={() => setActiveTab('dashboard')}
            />
          )}

          {activeTab === 'history' && (
            <HistoryView
              history={history}
              loading={dataLoading}
              onOpenReport={handleOpenSavedReport}
              onDeleteTask={async (id) => {
                await deleteHistoryTaskApi(id);
                setHistory((prev) => prev.filter((t) => t.id !== id));
                showToast('info', 'Removed research task.');
              }}
            />
          )}

          {activeTab === 'watchlist' && (
            <WatchlistView
              watchlist={watchlist}
              defaultPeriod={profile.defaultPeriod}
              defaultMarket={profile.preferredMarket}
              onAdd={async (inst) => {
                const item = await addWatchlistApi(inst);
                setWatchlist((prev) =>
                  prev.some((p) => p.id === item.id) ? prev : [item, ...prev],
                );
                showToast('info', `Added ${inst.exchange}:${inst.ticker} to watchlist.`);
              }}
              onRemove={async (id) => {
                await removeWatchlistApi(id);
                setWatchlist((prev) => prev.filter((w) => w.id !== id));
                showToast('info', 'Removed instrument from watchlist.');
              }}
              onLaunchResearch={handleStartResearch}
            />
          )}

          {activeTab === 'market-history' && (
            <MarketHistoryView watchlist={watchlist} />
          )}

          {activeTab === 'financial-statements' && (
            <FinancialStatementsView watchlist={watchlist} />
          )}

          {activeTab === 'import' && (
            <ImportDataView
              datasets={datasets}
              defaultPeriod={profile.defaultPeriod}
              onSaveDataset={async (ds) => {
                const saved = await saveDatasetApi(ds);
                setDatasets((prev) => [saved, ...prev]);
                showToast('info', `Saved dataset ${saved.fileName}.`);
                return saved;
              }}
              onDeleteDataset={async (id) => {
                await deleteDatasetApi(id);
                setDatasets((prev) => prev.filter((d) => d.id !== id));
                showToast('info', 'Deleted imported dataset.');
              }}
              onLaunchResearch={handleStartResearch}
            />
          )}

          {activeTab === 'preferences' && (
            <PreferencesView
              profile={profile}
              onSave={async (updates) => {
                const savedProfile = await updatePreferencesApi(updates);
                setProfile(savedProfile);
                document.documentElement.classList.toggle('dark', savedProfile.theme === 'dark');
                showToast('info', 'Preferences updated.');
              }}
            />
          )}
        </main>

        <footer className="border-t border-slate-200 dark:border-slate-800 px-6 py-3 text-xs text-slate-500 dark:text-slate-400 flex flex-wrap items-center justify-between gap-4">
          <span>StockPilot · Research &amp; Decision-Support Workspace</span>
          <span>Outputs are analytical interpretations, not personalized investment advice.</span>
        </footer>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <AppShell />
    </ErrorBoundary>
  );
}
