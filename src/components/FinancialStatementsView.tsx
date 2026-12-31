import React, { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import { fetchWatchlistFinancialStatementsApi } from '../lib/apiClient.ts';
import type {
  FinancialStatementCell,
  FinancialStatementName,
  FinancialStatementRow,
  FinancialStatementsResponse,
  WatchlistItem,
} from '../types/stockpilot.ts';

interface Props {
  watchlist: WatchlistItem[];
}

const STATEMENTS: Array<{ key: FinancialStatementName; label: string }> = [
  { key: 'incomeStatement', label: 'Income Statement' },
  { key: 'balanceSheet', label: 'Balance Sheet' },
  { key: 'cashFlow', label: 'Cash Flow Statement' },
];

const METRIC_LABELS: Record<string, string> = {
  totalRevenue: 'Total Revenue',
  netIncome: 'Net Income',
};

function displayMetricLabel(metric: string): string {
  return METRIC_LABELS[metric] ?? metric
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/^./, (character) => character.toUpperCase());
}

function displayCell(cell: FinancialStatementCell | null | undefined): string {
  if (cell == null) return '';
  if (cell.formatted != null) return String(cell.formatted);
  if (cell.raw != null) return String(cell.raw);
  return '';
}

function shouldDisplayMetric(
  statement: FinancialStatementName,
  metric: string,
  cell: FinancialStatementCell | null | undefined,
): boolean {
  if (metric === 'endDate' || cell == null) return false;

  // Net income is not an operating, investing, or financing cash-flow measure.
  if (statement === 'cashFlow' && metric === 'netIncome') return false;

  return displayCell(cell) !== '';
}

function csvCell(value: unknown): string {
  return `"${String(value ?? '').replace(/"/g, '""')}"`;
}

function downloadCsv(filename: string, rows: unknown[][]) {
  const csv = rows.map((row) => row.map(csvCell).join(',')).join('\r\n');
  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const FinancialStatementsView: React.FC<Props> = ({ watchlist }) => {
  const [selectedId, setSelectedId] = useState('');
  const [period, setPeriod] = useState<'annual' | 'quarterly'>('annual');
  const [data, setData] = useState<FinancialStatementsResponse | null>(null);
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

    fetchWatchlistFinancialStatementsApi(selectedId, period)
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Unable to load financial statements.');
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
    if (!data) return;
    const rows: unknown[][] = [['Statement', 'Period End', 'Metric', 'Raw Value', 'Formatted Value', 'Currency']];
    STATEMENTS.forEach(({ key, label }) => {
      data.statements[key].forEach((row: FinancialStatementRow) => {
        Object.entries(row.values).forEach(([metric, cell]) => {
          if (!shouldDisplayMetric(key, metric, cell)) return;

          rows.push([
            label,
            row.periodEnd ?? '',
            metric,
            cell?.raw ?? '',
            cell?.formatted ?? '',
            cell?.currencyCode ?? data.currency,
          ]);
        });
      });
    });
    if (rows.length > 1) {
      downloadCsv(`${selected?.ticker ?? data.providerSymbol}-${period}-financial-statements.csv`, rows);
    }
  };

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <div>
          <h2 className="text-base font-semibold">Financial Statements</h2>
          <p className="text-xs text-slate-500 mt-1">
            Provider-supplied income statements, balance sheets and cash flow statements.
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
            onChange={(e) => setPeriod(e.target.value as 'annual' | 'quarterly')}
            className="h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-700 rounded-lg"
          >
            <option value="annual">Annual</option>
            <option value="quarterly">Quarterly</option>
          </select>

          <button
            type="button"
            onClick={() => {
              if (!selectedId) return;
              setLoading(true);
              setError('');
              fetchWatchlistFinancialStatementsApi(selectedId, period)
                .then(setData)
                .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Unable to refresh statements.'))
                .finally(() => setLoading(false));
            }}
            disabled={!selectedId || loading}
            className="px-4 h-10 text-xs border border-slate-200 dark:border-slate-700 rounded-lg disabled:opacity-50"
          >
            Refresh
          </button>

          <button
            type="button"
            onClick={exportCsv}
            disabled={!data}
            className="inline-flex items-center gap-2 px-4 h-10 text-xs text-white bg-teal-700 hover:bg-teal-800 rounded-lg disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>

        {watchlist.length === 0 && <p className="text-xs text-slate-500">Add a stock to your watchlist before requesting financial statements.</p>}
        {error && <div role="alert" className="p-3 text-xs text-rose-700 bg-rose-50 dark:bg-rose-950/40 dark:text-rose-300 rounded-lg">{error}</div>}
        {loading && <p className="text-sm text-slate-500">Loading financial statements...</p>}
      </section>

      {data && (
        <>
          <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[
              ['Instrument', selected ? `${selected.exchange}:${selected.ticker}` : data.providerSymbol],
              ['Provider', data.provider],
              ['Currency', data.currency],
              ['Period type', data.period],
              ['Retrieved', new Date(data.retrievedAt).toLocaleString()],
            ].map(([label, value]) => (
              <div key={label} className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
                <div className="text-xs text-slate-500">{label}</div>
                <div className="text-sm font-medium mt-1 break-words">{value || 'Not supplied'}</div>
              </div>
            ))}
          </section>

          {data.warnings.length > 0 && (
            <div className="p-3 text-xs text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 rounded-lg">
              {data.warnings.map((warning, index) => <p key={index}>{warning}</p>)}
            </div>
          )}

          {STATEMENTS.map(({ key, label }) => {
            const statementRows = data.statements[key] ?? [];
            const metrics = Array.from(new Set(
              statementRows.flatMap((row: FinancialStatementRow) =>
                Object.entries(row.values)
                  .filter(([metric, cell]) =>
                    shouldDisplayMetric(key, metric, cell)
                  )
                  .map(([metric]) => metric),
              ),
            ));

            return (
              <section key={key} className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
                <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
                  <h3 className="text-sm font-semibold">{label}</h3>
                  <span className="text-xs text-slate-500">
                    {statementRows.length} periods · {metrics.length} populated metrics
                  </span>
                </div>

                {statementRows.length === 0 || metrics.length === 0 ? (
                  <p className="p-5 text-xs text-slate-500">
                    {key === 'cashFlow' && data.unavailableStatements.includes(key)
                      ? 'Cash Flow Statement unavailable - the provider did not supply operating, investing, or financing cash-flow metrics.'
                      : data.unavailableStatements.includes(key) || statementRows.length > 0
                        ? 'No financial metrics with actual values were supplied by the provider. Reporting dates, if present, are shown above.'
                        : 'No records were returned for this statement.'}
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 dark:bg-slate-800">
                        <tr>
                          <th className="px-4 py-3 text-left whitespace-nowrap">Metric</th>
                          {statementRows.map((row, index) => (
                            <th key={`${row.periodEnd}-${index}`} className="px-4 py-3 text-right whitespace-nowrap">
                              {row.periodEnd ?? 'Period not supplied'}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {metrics.map((metric) => (
                          <tr key={metric}>
                            <td className="px-4 py-3 font-medium whitespace-nowrap">{displayMetricLabel(metric)}</td>
                            {statementRows.map((row, index) => (
                              <td key={`${row.periodEnd}-${index}`} className="px-4 py-3 text-right tabular-nums whitespace-nowrap">
                                {displayCell(row.values[metric]) || '—'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            );
          })}
        </>
      )}
    </div>
  );
};
