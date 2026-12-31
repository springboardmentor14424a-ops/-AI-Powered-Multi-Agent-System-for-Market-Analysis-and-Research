import React, { useEffect, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { fetchWatchlistMarketHistoryApi } from '../lib/apiClient.ts';
import type {
  AnalysisPeriod,
  MarketHistoryResponse,
  OhlcvBar,
  WatchlistItem,
} from '../types/stockpilot.ts';

interface Props {
  watchlist: WatchlistItem[];
}

function downloadCsv(filename: string, rows: string[][]) {
  const csv = rows.map((row) =>
    row.map((value) => `"${String(value ?? '').replace(/"/g, '""')}"`).join(','),
  ).join('\r\n');

  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const MarketHistoryView: React.FC<Props> = ({ watchlist }) => {
  const [selectedId, setSelectedId] = useState('');
  const [period, setPeriod] = useState<AnalysisPeriod>('1Y');
  const [data, setData] = useState<MarketHistoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!selectedId || !watchlist.some((item) => item.id === selectedId)) {
      setData(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError('');
    setData(null);

    fetchWatchlistMarketHistoryApi(selectedId, period)
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load market history.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedId, period, watchlist]);

  const selected = watchlist.find((item) => item.id === selectedId);

  const exportCsv = () => {
    if (!data?.bars.length) return;
    const headers = ['Date', 'Open', 'High', 'Low', 'Close', 'Adjusted Close', 'Volume'];
    const rows = data.bars.map((bar: OhlcvBar) => [
      bar.date, String(bar.open), String(bar.high), String(bar.low),
      String(bar.close), bar.adjClose == null ? '' : String(bar.adjClose),
      String(bar.volume),
    ]);
    downloadCsv(`${data.symbol}-${period}-market-history.csv`, [headers, ...rows]);
  };

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <div>
          <h2 className="text-base font-semibold">Historical Market Data</h2>
          <p className="text-xs text-slate-500 mt-1">
            Historical daily open, high, low, close and volume data for saved stocks.
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="h-10 min-w-[240px] px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-700 rounded-lg"
          >
            <option value="">Select a saved stock</option>
            {watchlist.map((item) => (
              <option key={item.id} value={item.id}>
                {item.exchange}:{item.ticker} — {item.companyName}
              </option>
            ))}
          </select>

          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value as AnalysisPeriod)}
            className="h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-700 rounded-lg"
          >
            {(['1M', '3M', '6M', '1Y', '5Y'] as AnalysisPeriod[]).map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => {
              if (selectedId) setPeriod((current) => current);
              if (selectedId) {
                setData(null);
                setLoading(true);
                setError('');
                fetchWatchlistMarketHistoryApi(selectedId, period)
                  .then(setData)
                  .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to refresh data.'))
                  .finally(() => setLoading(false));
              }
            }}
            disabled={!selectedId || loading}
            className="inline-flex items-center gap-2 px-4 h-10 text-xs border border-slate-200 dark:border-slate-700 rounded-lg disabled:opacity-50"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>

          <button
            type="button"
            onClick={exportCsv}
            disabled={!data?.bars.length}
            className="inline-flex items-center gap-2 px-4 h-10 text-xs text-white bg-teal-700 hover:bg-teal-800 rounded-lg disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>

        {watchlist.length === 0 && (
          <p className="text-xs text-slate-500">Add a stock to your watchlist before requesting market data.</p>
        )}
        {error && <div role="alert" className="p-3 text-xs text-rose-700 bg-rose-50 dark:bg-rose-950/40 dark:text-rose-300 rounded-lg">{error}</div>}
        {loading && <p className="text-sm text-slate-500">Loading market history...</p>}
      </section>

      {data && (
        <>
          <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[
              ['Instrument', selected ? `${selected.exchange}:${selected.ticker}` : data.symbol],
              ['Currency', data.currency],
              ['Provider', data.validation.provider],
              ['Retrieved', new Date(data.validation.retrievedAt).toLocaleString()],
              ['Date range', `${data.validation.dateFrom} – ${data.validation.dateTo}`],
              ['Exchange timezone', data.exchangeTimezone],
              ['Rows', String(data.validation.totalRows)],
              ['Price basis', data.validation.priceBasis],
            ].map(([label, value]) => (
              <div key={label} className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
                <div className="text-xs text-slate-500">{label}</div>
                <div className="text-sm font-medium mt-1 break-words">{value || 'Not supplied'}</div>
              </div>
            ))}
          </section>

          {(data.validation.warnings.length > 0 || data.validation.isStale) && (
            <div className="p-3 text-xs text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 rounded-lg">
              {data.validation.isStale && <p>Provider data is marked as stale.</p>}
              {data.validation.warnings.map((warning, index) => <p key={index}>{warning}</p>)}
            </div>
          )}

          <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
            <div className="p-5 border-b border-slate-200 dark:border-slate-800">
              <h3 className="text-sm font-semibold">Daily OHLCV Records ({data.bars.length})</h3>
            </div>
            {data.bars.length === 0 ? (
              <p className="p-6 text-sm text-slate-500">No market records were returned by the provider.</p>
            ) : (
              <div className="overflow-x-auto max-h-[650px]">
                <table className="w-full text-xs text-right">
                  <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800">
                    <tr>
                      {['Date', 'Open', 'High', 'Low', 'Close', 'Adj. Close', 'Volume'].map((heading) => (
                        <th key={heading} className="px-4 py-3 font-semibold whitespace-nowrap">{heading}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {[...data.bars].reverse().map((bar) => (
                      <tr key={bar.date}>
                        <td className="px-4 py-3 text-left whitespace-nowrap">{bar.date}</td>
                        {[bar.open, bar.high, bar.low, bar.close, bar.adjClose, bar.volume].map((value, index) => (
                          <td key={index} className="px-4 py-3 tabular-nums whitespace-nowrap">
                            {value == null ? '—' : index === 5 ? Number(value).toLocaleString() : Number(value).toLocaleString(undefined, { maximumFractionDigits: 4 })}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
};
