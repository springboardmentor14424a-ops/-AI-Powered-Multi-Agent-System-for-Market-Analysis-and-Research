import React, { useState } from 'react';
import { BookmarkPlus, Play, Search, Trash2 } from 'lucide-react';
import { authFetch } from '../lib/apiClient.ts';
import type {
  AnalysisPeriod,
  DataSourceMode,
  Instrument,
  MarketCode,
  WatchlistItem,
} from '../types/stockpilot.ts';

interface WatchlistViewProps {
  watchlist: WatchlistItem[];
  defaultPeriod: AnalysisPeriod;
  defaultMarket: MarketCode;
  onAdd: (instrument: Instrument) => Promise<void>;
  onRemove: (itemId: string) => Promise<void>;
  onLaunchResearch: (params: {
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
  }) => void;
}

export const WatchlistView: React.FC<WatchlistViewProps> = ({
  watchlist,
  defaultPeriod,
  defaultMarket,
  onAdd,
  onRemove,
  onLaunchResearch,
}) => {
  const [query, setQuery] = useState('');
  const [market, setMarket] = useState<MarketCode>(defaultMarket);
  const [results, setResults] = useState<Instrument[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSearching(true);
    setError(null);
    try {
      const resp = await authFetch(
        `/api/v1/instruments/search?q=${encodeURIComponent(query)}&market=${encodeURIComponent(market)}`,
      );
      if (!resp.ok) throw new Error('Search failed');
      const data = (await resp.json()) as { results: Instrument[] };
      setResults(data.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to search instruments.');
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Add Instrument to Watchlist
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Search NSE, BSE, NASDAQ, or NYSE symbols. Duplicate exchange+ticker entries are
            automatically prevented.
          </p>
        </div>

        <form onSubmit={handleSearch} className="flex flex-wrap gap-3">
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value as MarketCode)}
            className="h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
          >
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>

          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by company name or ticker..."
              className="w-full h-10 pl-9 pr-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            />
          </div>

          <button
            type="submit"
            disabled={searching}
            className="h-10 px-4 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg whitespace-nowrap"
          >
            {searching ? 'Searching...' : 'Find Instruments'}
          </button>
        </form>

        {error && (
          <div className="p-3 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 rounded-lg">
            {error}
          </div>
        )}

        {results.length > 0 && (
          <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg max-h-60 overflow-y-auto">
            {results.map((inst) => (
              <div
                key={`${inst.exchange}:${inst.ticker}`}
                className="px-4 py-2.5 flex items-center justify-between gap-4"
              >
                <div>
                  <div className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {inst.companyName}
                  </div>
                  <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                    {inst.exchange}:{inst.ticker} · {inst.providerSymbol} · {inst.currency}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void onAdd(inst)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-teal-700 dark:text-teal-400 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-md whitespace-nowrap"
                >
                  <BookmarkPlus className="w-3.5 h-3.5" />
                  <span>Add</span>
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Saved Stocks ({watchlist.length})
        </h3>

        {watchlist.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
            No saved stocks in your watchlist yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg">
            {watchlist.map((item) => (
              <div
                key={item.id}
                className="px-4 py-3 flex flex-wrap items-center justify-between gap-4"
              >
                <div>
                  <div className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {item.companyName}
                  </div>
                  <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                    {item.exchange}:{item.ticker} · {item.providerSymbol} · {item.currency}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      onLaunchResearch({
                        instrument: {
                          ticker: item.ticker,
                          companyName: item.companyName,
                          exchange: item.exchange,
                          providerSymbol: item.providerSymbol,
                          currency: item.currency,
                          provider: 'watchlist',
                        },
                        period: defaultPeriod,
                        dataSourceMode: 'live',
                      })
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-md whitespace-nowrap"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>Run Research</span>
                  </button>
                  <button
                    type="button"
                    disabled={removingId === item.id}
                    onClick={async () => {
                      setRemovingId(item.id);
                      try {
                        await onRemove(item.id);
                      } finally {
                        setRemovingId(null);
                      }
                    }}
                    className="p-2 text-slate-400 hover:text-rose-600 dark:hover:text-rose-400"
                    aria-label={`Remove ${item.ticker}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
