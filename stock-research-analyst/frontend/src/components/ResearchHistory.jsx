import { useCallback, useEffect, useState } from "react";
import { api, periodLabel } from "../api.js";
import PriceModal from "./PriceModal.jsx";
import StockSearch from "./StockSearch.jsx";
import { Alert, Empty, Spinner } from "./ui.jsx";

const STATUS_CLASS = {
  Pending: "badge badge-neutral",
  Processing: "badge badge-fair animate-pulse-glow",
  Completed: "badge badge-good",
  Failed: "badge badge-weak",
};

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString() : "—");

export default function ResearchHistory({ prefs, onStartResearch, refreshKey }) {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [report, setReport] = useState(null);
  const [starting, setStarting] = useState(null);
  const [detailsFor, setDetailsFor] = useState(null);

  const load = useCallback(() => {
    return api
      .getResearchHistory()
      .then((t) => {
        setTasks(t);
        setError("");
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  // keep polling while any task is still running
  const hasActive = tasks.some((t) => t.status === "Pending" || t.status === "Processing");
  useEffect(() => {
    if (!hasActive) return;
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [hasActive, load]);

  async function start(stock) {
    setStarting(stock.ticker);
    setError("");
    try {
      await onStartResearch(stock.ticker, stock.market);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setStarting(null);
    }
  }

  async function openReport(task) {
    try {
      setReport(await api.getResearch(task.task_id));
    } catch (e) {
      setError(e.message);
    }
  }

  useEffect(() => {
    if (!report) return;
    const onKey = (e) => e.key === "Escape" && setReport(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [report]);

  return (
    <div className="space-y-6">
      <section className="card space-y-3">
        <div>
          <h2 className="text-lg font-semibold">Start new research</h2>
          <p className="text-sm text-ink-300">
            Uses your saved period (<span className="text-neon-300">{periodLabel(prefs?.analysis_period)}</span>). Change it under Preferences.
          </p>
        </div>
        <StockSearch defaultMarket={prefs?.market ?? "NASDAQ"} actionLabel="Research" onSelect={start} busyTicker={starting} />
      </section>

      <section className="card space-y-3">
        <h2 className="text-lg font-semibold">Research history</h2>
        <Alert>{error}</Alert>
        {loading ? (
          <Spinner />
        ) : tasks.length === 0 ? (
          <Empty>No research yet. Search for a stock above to get started.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-ink-600">
                <tr>
                  <th className="th">Company</th>
                  <th className="th">Market</th>
                  <th className="th">Period</th>
                  <th className="th">Date</th>
                  <th className="th">Status</th>
                  <th className="th" />
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-700">
                {tasks.map((t) => (
                  <tr key={t.task_id} className="row">
                    <td className="px-3 py-3">
                      <span className="font-semibold">{t.company_name}</span>{" "}
                      <span className="font-mono text-xs text-neon-300">({t.ticker})</span>
                    </td>
                    <td className="px-3 py-3">{t.market}</td>
                    <td className="px-3 py-3">{periodLabel(t.analysis_period)}</td>
                    <td className="px-3 py-3 text-ink-300">{fmtDate(t.created_at)}</td>
                    <td className="px-3 py-3">
                      <span className={STATUS_CLASS[t.status] ?? "badge badge-neutral"}>{t.status}</span>
                      {t.status === "Failed" && t.error_message && <p className="mt-1 max-w-xs text-xs text-red-300">{t.error_message}</p>}
                    </td>
                    <td className="space-x-2 whitespace-nowrap px-3 py-3 text-right">
                      <button className="btn-secondary" onClick={() => setDetailsFor(t)}>Details</button>
                      {t.status === "Completed" && <button className="btn-secondary" onClick={() => openReport(t)}>Open report</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {detailsFor && (
        <PriceModal ticker={detailsFor.ticker} market={detailsFor.market} defaultPeriod={detailsFor.analysis_period} onClose={() => setDetailsFor(null)} />
      )}

      {report && (
        <div className="fixed inset-0 z-20 flex animate-fade-in items-center justify-center bg-black/75 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" onClick={() => setReport(null)}>
          <div className="max-h-[88vh] w-full max-w-3xl animate-fade-up overflow-y-auto rounded-2xl border border-neon-400/30 bg-ink-850 p-6 shadow-glow" onClick={(e) => e.stopPropagation()}>
            <div className="mb-4 flex items-center justify-between gap-3">
              <h3 className="text-lg font-semibold"><span className="gradient-text">{report.company_name}</span> ({report.ticker}) report</h3>
              <button className="btn-secondary" onClick={() => setReport(null)}>Close</button>
            </div>
            {/* rendered as plain text on purpose: report content is never injected as HTML */}
            <pre className="whitespace-pre-wrap rounded-lg border border-ink-600 bg-ink-900 p-4 font-sans text-sm leading-relaxed text-ink-200">{report.report}</pre>
          </div>
        </div>
      )}
    </div>
  );
}
