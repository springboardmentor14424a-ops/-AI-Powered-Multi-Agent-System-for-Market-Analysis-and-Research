import { useState } from "react";
import { api } from "../api.js";
import SupervisorReport from "./SupervisorReport.jsx";

export default function ResearchHistory({ history, setHistory, onError }) {
  const [question, setQuestion] = useState("");
  const [runningId, setRunningId] = useState(null);
  const [progress, setProgress] = useState([]);
  const [report, setReport] = useState(null);

  const setStatus = (id, status) =>
    setHistory((list) => list.map((t) => (t.task_id === id ? { ...t, status } : t)));

  async function runTask(task) {
    const id = task.task_id;
    setRunningId(id);
    setReport(null);
    setProgress([]);
    setStatus(id, "Running");
    // Ask the backend every second what the agents are doing
    const timer = setInterval(async () => {
      try {
        const data = await api(`/research-tasks/${id}/progress`);
        setProgress(data.agents);
      } catch {
        // a missed update is fine; the next one will follow
      }
    }, 1000);
    try {
      const output = await api(`/research-tasks/${id}/run?question=${encodeURIComponent(question)}`, { method: "POST" });
      const overall = output.report.overall_status;
      setStatus(id, overall === "Completed with gaps" ? "Incomplete" : overall);
      setReport(output);
    } catch (err) {
      setStatus(id, "Failed");
      onError(err);
    } finally {
      clearInterval(timer);
      setRunningId(null);
    }
  }

  // Opens a saved report without running the research again
  async function viewReport(task) {
    setReport(null);
    try {
      setReport(await api(`/research-tasks/${task.task_id}/report`));
    } catch (err) {
      onError(err);
    }
  }

  return (
    <>
      <section className="card">
        <input style={{ width: "100%" }} maxLength={200} value={question}
               placeholder="What do you want to know? e.g. Analyse profitability of Reliance"
               onChange={(e) => setQuestion(e.target.value)} />
        {history.length === 0 ? (
          <p className="muted">No research yet. Click Start research on a stock, then run it from here.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Ticker</th><th>Market</th><th>Period</th><th>Date</th><th>Status</th><th>Report</th></tr>
              </thead>
              <tbody>
                {history.map((t) => (
                  <tr key={t.task_id}>
                    <td>{t.ticker}</td><td>{t.market}</td><td>{t.requested_period}</td>
                    <td>{new Date(t.created_at).toLocaleDateString()}</td><td>{t.status}</td>
                    <td>
                      <button className="link-btn link-blue" disabled={runningId !== null} onClick={() => runTask(t)}>
                        {runningId === t.task_id ? "Running..." : "Run research"}
                      </button>
                      {(t.status === "Completed" || t.status === "Incomplete") && (
                        <button className="link-btn link-blue" style={{ marginLeft: 16 }}
                                disabled={runningId !== null} onClick={() => viewReport(t)}>
                          View report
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

      {runningId !== null && (
        <section className="card">
          <h4>Live progress</h4>
          {progress.length === 0 && <p className="muted">Starting...</p>}
          <ul className="list">
            {progress.map((p) => <li key={p.agent}><strong>{p.agent}</strong><span>{p.state}</span></li>)}
          </ul>
        </section>
      )}
      {report && <SupervisorReport output={report} />}
    </>
  );
}
