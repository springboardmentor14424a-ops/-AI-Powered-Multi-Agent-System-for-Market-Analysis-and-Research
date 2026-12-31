import React, { useState } from 'react';
import { ArrowUpRight, Search, Trash2 } from 'lucide-react';
import type { ResearchTaskRecord, TaskStatus } from '../types/stockpilot.ts';

interface HistoryViewProps {
  history: ResearchTaskRecord[];
  loading: boolean;
  onOpenReport: (taskId: string) => void;
  onDeleteTask: (taskId: string) => Promise<void>;
}

function formatFirestoreDate(val: unknown): string {
  if (!val) return 'Just now';
  if (typeof val === 'object' && val !== null && 'toDate' in val && typeof (val as { toDate: () => Date }).toDate === 'function') {
    return (val as { toDate: () => Date }).toDate().toISOString().slice(0, 16).replace('T', ' ');
  }
  if (val instanceof Date) return val.toISOString().slice(0, 16).replace('T', ' ');
  return String(val).slice(0, 16);
}

export const HistoryView: React.FC<HistoryViewProps> = ({
  history,
  loading,
  onOpenReport,
  onDeleteTask,
}) => {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | TaskStatus>('all');
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const filtered = history.filter((t) => {
    const matchesStatus = statusFilter === 'all' || t.status === statusFilter;
    if (!matchesStatus) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      t.ticker.toLowerCase().includes(q) ||
      t.companyName.toLowerCase().includes(q) ||
      t.exchange.toLowerCase().includes(q)
    );
  });

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Research Task History
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            User-scoped audit log of executed research tasks and persisted reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter ticker or company"
              className="h-9 pl-9 pr-3 text-xs bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | TaskStatus)}
            className="h-9 px-3 text-xs bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
          >
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="partial">Partial</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="py-10 text-center text-xs text-slate-500">Loading research history...</div>
      ) : filtered.length === 0 ? (
        <div className="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
          No matching research tasks found.
        </div>
      ) : (
        <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-950 text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="py-2.5 px-3 font-medium">Company</th>
                <th className="py-2.5 px-3 font-medium">Exchange / Ticker</th>
                <th className="py-2.5 px-3 font-medium">Period</th>
                <th className="py-2.5 px-3 font-medium">Mode</th>
                <th className="py-2.5 px-3 font-medium">Date (UTC)</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {filtered.map((task) => (
                <tr key={task.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="py-3 px-3 font-medium text-slate-900 dark:text-slate-100">
                    <div>{task.companyName}</div>
                    {task.errorSummary && (
                      <div className="text-[11px] text-rose-600 dark:text-rose-400 mt-0.5">
                        {task.errorSummary}
                      </div>
                    )}
                  </td>
                  <td className="py-3 px-3 font-mono">
                    {task.exchange}:{task.ticker}
                  </td>
                  <td className="py-3 px-3 font-mono tabular-nums">{task.period}</td>
                  <td className="py-3 px-3 text-slate-600 dark:text-slate-400">
                    {task.dataSourceMode}
                  </td>
                  <td className="py-3 px-3 font-mono tabular-nums text-slate-500 dark:text-slate-400">
                    {formatFirestoreDate(task.createdAt)}
                  </td>
                  <td className="py-3 px-3">
                    <span
                      className={`font-medium ${
                        task.status === 'completed'
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : task.status === 'partial'
                            ? 'text-amber-600 dark:text-amber-400'
                            : task.status === 'failed'
                              ? 'text-rose-600 dark:text-rose-400'
                              : 'text-slate-500'
                      }`}
                    >
                      {task.status}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-right">
                    <div className="inline-flex items-center gap-3">
                      {(task.status === 'completed' || task.status === 'partial') && (
                        <button
                          type="button"
                          onClick={() => onOpenReport(task.id)}
                          className="inline-flex items-center gap-1 text-teal-700 dark:text-teal-400 font-medium hover:underline whitespace-nowrap"
                        >
                          <span>Open Report</span>
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={deletingId === task.id}
                        onClick={async () => {
                          setDeletingId(task.id);
                          try {
                            await onDeleteTask(task.id);
                          } finally {
                            setDeletingId(null);
                          }
                        }}
                        aria-label={`Delete task ${task.ticker}`}
                        className="text-slate-400 hover:text-rose-600 dark:hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
