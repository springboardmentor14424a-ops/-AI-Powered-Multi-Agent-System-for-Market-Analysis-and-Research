import React, { useEffect, useState } from 'react';
import { ArrowUpRight, BookmarkPlus, Play, Search } from 'lucide-react';
import { authFetch } from '../lib/apiClient.ts';
import type {
  AnalysisPeriod,
  DataSourceMode,
  ImportedDatasetRecord,
  Instrument,
  MarketCode,
  ResearchTaskRecord,
  UserProfile,
  WatchlistItem,
} from '../types/stockpilot.ts';

interface DashboardViewProps {
  profile: UserProfile;
  watchlist: WatchlistItem[];
  history: ResearchTaskRecord[];
  datasets: ImportedDatasetRecord[];
  onStartResearch: (params: {
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
    dataset?: ImportedDatasetRecord;
  }) => void;
  onAddToWatchlist: (instrument: Instrument) => Promise<void>;
  onOpenReport: (taskId: string) => void;
  onNavigate: (tab: 'dashboard' | 'workspace' | 'history' | 'watchlist' | 'import' | 'preferences') => void;
}

const MARKETS: MarketCode[] = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
const PERIODS: AnalysisPeriod[] = ['1M', '3M', '6M', '1Y', '5Y'];

export const DashboardView: React.FC<DashboardViewProps> = ({
  profile,
  watchlist,
  history,
  datasets,
  onStartResearch,
  onAddToWatchlist,
  onOpenReport,
  onNavigate,
}) => {
  const [query, setQuery] = useState('');
  const [market, setMarket] = useState<MarketCode>(profile.preferredMarket);
  const [period, setPeriod] = useState<AnalysisPeriod>(profile.defaultPeriod);
  const [mode, setMode] = useState<DataSourceMode>('live');
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('');
  const [results, setResults] = useState<Instrument[]>([]);
  const [selectedInstrument, setSelectedInstrument] = useState<Instrument | null>(null);
  const [searching, setSearching] = useState(false);
  const [launching, setLaunching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [addingTicker, setAddingTicker] = useState<string | null>(null);

  useEffect(() => {
    setMarket(profile.preferredMarket);
    setPeriod(profile.defaultPeriod);
  }, [profile.preferredMarket, profile.defaultPeriod]);

  const runSearch = async (searchText: string, mkt: MarketCode) => {
    setSearching(true);
    setSearchError(null);
    try {
      const resp = await authFetch(
        `/api/v1/instruments/search?q=${encodeURIComponent(searchText)}&market=${encodeURIComponent(mkt)}`,
      );
      if (!resp.ok) {
        const err = (await resp.json()) as { error?: string };
        throw new Error(err.error || 'Search failed');
      }
      const data = (await resp.json()) as { results: Instrument[] };
      setResults(data.results);
      setSelectedInstrument((prev) => {
        if (data.results.length === 0) return null;
        if (prev && data.results.some((r) => r.exchange === prev.exchange && r.ticker === prev.ticker)) {
          return prev;
        }
        return data.results[0];
      });
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : 'Unable to search instruments.');
    } finally {
      setSearching(false);
    }
  };

  useEffect(() => {
    void runSearch('', market);
  }, [market]);

  const handleLaunch = (e: React.FormEvent) => {
    e.preventDefault();
    if (launching) return;
    if (mode === 'csv_import') {
      const ds = datasets.find((d) => d.id === selectedDatasetId) ?? datasets[0];
      if (!ds) {
        setSearchError('No imported CSV/Excel dataset found. Upload one in Import Data first.');
        return;
      }
      setLaunching(true);
      onStartResearch({
        instrument: {
          ticker: ds.ticker,
          companyName: ds.companyName,
          exchange: ds.exchange,
          providerSymbol: ds.ticker,
          currency: ds.currency,
          provider: 'user-csv-import',
        },
        period,
        dataSourceMode: 'csv_import',
        dataset: ds,
      });
      setTimeout(() => setLaunching(false), 1200);
      return;
    }

    if (!selectedInstrument) {
      setSearchError('Select a verified company instrument from the search list first.');
      return;
    }
    setLaunching(true);
    onStartResearch({
      instrument: selectedInstrument,
      period,
      dataSourceMode: mode,
    });
    setTimeout(() => setLaunching(false), 1200);
  };

  const completedCount = history.filter((t) => t.status === 'completed' || t.status === 'partial').length;

  return (
    <div className="space-y-8">
      {/* KPI Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">Default Exchange</div>
          <div className="mt-1 text-xl font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
            {profile.preferredMarket}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Window: {profile.defaultPeriod}
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">Research Tasks</div>
          <div className="mt-1 text-xl font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
            {history.length}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {completedCount} completed reports
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">Saved Watchlist</div>
          <div className="mt-1 text-xl font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
            {watchlist.length}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Monitored instruments
          </div>
        </div>
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">Imported Datasets</div>
          <div className="mt-1 text-xl font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
            {datasets.length}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            CSV &amp; Excel OHLCV sets
          </div>
        </div>
      </div>

      {/* Primary Focal Anchor: Stock Search & Multi-Agent Research Launch */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Start Multi-Agent Stock Research
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Select a canonical exchange instrument, analysis window, and data mode to dispatch all
              four specialist agents.
            </p>
          </div>

          <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg">
            {(
              [
                ['live', 'Live Market Data'],
                ['demo', 'Offline Demo'],
                ['csv_import', 'Imported CSV'],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setMode(val)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  mode === val
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleLaunch} className="space-y-4">
          {mode !== 'csv_import' ? (
            <>
              <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                <div className="md:col-span-3">
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                    Exchange
                  </label>
                  <select
                    value={market}
                    onChange={(e) => {
                      setMarket(e.target.value as MarketCode);
                      setSelectedInstrument(null);
                    }}
                    className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-600"
                  >
                    {MARKETS.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-6">
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                    Search Company or Ticker
                  </label>
                  <div className="relative flex gap-2">
                    <div className="relative flex-1">
                      <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                      <input
                        type="text"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            void runSearch(query, market);
                          }
                        }}
                        placeholder={
                          market === 'NSE' || market === 'BSE'
                            ? 'e.g. RELIANCE, TCS, Infosys'
                            : 'e.g. AAPL, MSFT, NVIDIA'
                        }
                        className="w-full h-10 pl-9 pr-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-600"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => void runSearch(query, market)}
                      disabled={searching}
                      className="h-10 px-4 text-xs font-medium bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 rounded-lg transition-colors whitespace-nowrap shrink-0"
                    >
                      {searching ? 'Searching...' : 'Search'}
                    </button>
                  </div>
                </div>

                <div className="md:col-span-3">
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                    Price Window
                  </label>
                  <select
                    value={period}
                    onChange={(e) => setPeriod(e.target.value as AnalysisPeriod)}
                    className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-600"
                  >
                    {PERIODS.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {searchError && (
                <div className="p-3 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-900 rounded-lg">
                  {searchError}
                </div>
              )}

              <div className="border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
                <div className="px-4 py-2.5 bg-slate-50 dark:bg-slate-950 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
                  <span>Matching Instruments ({results.length})</span>
                  {selectedInstrument && (
                    <span className="font-mono text-teal-700 dark:text-teal-400 font-medium">
                      Selected: {selectedInstrument.exchange}:{selectedInstrument.ticker} (
                      {selectedInstrument.providerSymbol})
                    </span>
                  )}
                </div>
                {results.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
                    {searching ? 'Searching instruments...' : 'No instruments matched your query.'}
                  </div>
                ) : (
                  <div className="max-h-56 overflow-y-auto divide-y divide-slate-200 dark:divide-slate-800">
                    {results.map((inst) => {
                      const isSelected =
                        selectedInstrument?.ticker === inst.ticker &&
                        selectedInstrument?.exchange === inst.exchange;
                      return (
                        <div
                          key={`${inst.exchange}:${inst.ticker}`}
                          onClick={() => setSelectedInstrument(inst)}
                          className={`px-4 py-2.5 flex items-center justify-between gap-4 cursor-pointer transition-colors ${
                            isSelected
                              ? 'bg-teal-50/70 dark:bg-teal-950/30'
                              : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                              {inst.companyName}
                            </div>
                            <div className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                              {inst.exchange}:{inst.ticker} · {inst.providerSymbol} · {inst.currency}
                              {inst.sector ? ` · ${inst.sector}` : ''}
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={addingTicker === inst.ticker}
                            onClick={async (ev) => {
                              ev.stopPropagation();
                              setAddingTicker(inst.ticker);
                              try {
                                await onAddToWatchlist(inst);
                              } finally {
                                setAddingTicker(null);
                              }
                            }}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 hover:text-teal-700 dark:hover:text-teal-400 border border-slate-200 dark:border-slate-700 rounded-md whitespace-nowrap shrink-0"
                          >
                            <BookmarkPlus className="w-3.5 h-3.5" />
                            <span>{addingTicker === inst.ticker ? 'Saving...' : 'Watchlist'}</span>
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Select Imported OHLCV Dataset
                </label>
                {datasets.length === 0 ? (
                  <div className="p-3 text-xs text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-800 rounded-lg flex items-center justify-between">
                    <span>No imported datasets yet.</span>
                    <button
                      type="button"
                      onClick={() => onNavigate('import')}
                      className="text-teal-700 dark:text-teal-400 font-medium hover:underline"
                    >
                      Upload CSV/Excel
                    </button>
                  </div>
                ) : (
                  <select
                    value={selectedDatasetId || datasets[0]?.id}
                    onChange={(e) => setSelectedDatasetId(e.target.value)}
                    className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
                  >
                    {datasets.map((ds) => (
                      <option key={ds.id} value={ds.id}>
                        {ds.exchange}:{ds.ticker} — {ds.fileName} ({ds.rowCount} rows)
                      </option>
                    ))}
                  </select>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                  Analysis Label Period
                </label>
                <select
                  value={period}
                  onChange={(e) => setPeriod(e.target.value as AnalysisPeriod)}
                  className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
                >
                  {PERIODS.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {mode === 'demo'
                ? 'Offline Demo runs deterministic sample OHLCV, financial statements, and labeled demo news without external calls.'
                : mode === 'csv_import'
                  ? 'Imported CSV runs technical and risk analytics directly on your uploaded rows.'
                  : 'Live mode retrieves market history, financial statements, and permitted RSS news with Gemini synthesis.'}
            </p>
            <button
              type="submit"
              disabled={launching}
              className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              <Play className="w-4 h-4" />
              <span>{launching ? 'Starting...' : 'Run Multi-Agent Research'}</span>
            </button>
          </div>
        </form>
      </section>

      {/* Two-Column Secondary Section: Recent Research & Watchlist */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <section className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Recent Research History
            </h3>
            <button
              type="button"
              onClick={() => onNavigate('history')}
              className="text-xs font-medium text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap"
            >
              View all
            </button>
          </div>

          {history.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
              No research tasks yet. Select an instrument above to generate your first report.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                    <th className="py-2 font-medium">Instrument</th>
                    <th className="py-2 font-medium">Period</th>
                    <th className="py-2 font-medium">Mode</th>
                    <th className="py-2 font-medium">Status</th>
                    <th className="py-2 font-medium text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {history.slice(0, 6).map((task) => (
                    <tr key={task.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-2.5">
                        <div className="font-medium text-slate-900 dark:text-slate-100">
                          {task.companyName}
                        </div>
                        <div className="font-mono text-slate-500 dark:text-slate-400">
                          {task.exchange}:{task.ticker}
                        </div>
                      </td>
                      <td className="py-2.5 font-mono tabular-nums">{task.period}</td>
                      <td className="py-2.5 text-slate-600 dark:text-slate-400">
                        {task.dataSourceMode}
                      </td>
                      <td className="py-2.5">
                        <span
                          className={`font-medium ${
                            task.status === 'completed'
                              ? 'text-emerald-600 dark:text-emerald-400'
                              : task.status === 'partial'
                                ? 'text-amber-600 dark:text-amber-400'
                                : task.status === 'failed'
                                  ? 'text-rose-600 dark:text-rose-400'
                                  : 'text-slate-600 dark:text-slate-400'
                          }`}
                        >
                          {task.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        {(task.status === 'completed' || task.status === 'partial') && (
                          <button
                            type="button"
                            onClick={() => onOpenReport(task.id)}
                            className="inline-flex items-center gap-1 text-teal-700 dark:text-teal-400 font-medium hover:underline"
                          >
                            <span>Open</span>
                            <ArrowUpRight className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Saved Watchlist
            </h3>
            <button
              type="button"
              onClick={() => onNavigate('watchlist')}
              className="text-xs font-medium text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap"
            >
              Manage
            </button>
          </div>

          {watchlist.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
              Your watchlist is empty. Click Watchlist on any search result to save it.
            </div>
          ) : (
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {watchlist.slice(0, 6).map((item) => (
                <div key={item.id} className="py-2.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">
                      {item.companyName}
                    </div>
                    <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                      {item.exchange}:{item.ticker} · {item.currency}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onStartResearch({
                        instrument: {
                          ticker: item.ticker,
                          companyName: item.companyName,
                          exchange: item.exchange,
                          providerSymbol: item.providerSymbol,
                          currency: item.currency,
                          provider: 'watchlist',
                        },
                        period: profile.defaultPeriod,
                        dataSourceMode: mode === 'csv_import' ? 'live' : mode,
                      })
                    }
                    className="px-3 py-1.5 text-xs font-medium text-teal-700 dark:text-teal-400 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-md whitespace-nowrap shrink-0"
                  >
                    Research
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
