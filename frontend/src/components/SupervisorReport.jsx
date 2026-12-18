import { useRef } from "react";

const box = { padding: "12px 14px", marginBottom: 12, borderRadius: 12, border: "1px solid #e0dcff" };
const cell = { border: "1px solid #ccc", padding: "6px 8px", textAlign: "left", verticalAlign: "top" };
const table = { width: "100%", borderCollapse: "collapse" };
const pdfButton = {
  background: "linear-gradient(90deg, #7c3aed, #2563eb)",
  color: "#fff",
  border: "none",
  borderRadius: 10,
  padding: "12px 22px",
  fontSize: 15,
  fontWeight: 700,
  cursor: "pointer",
  boxShadow: "0 0 18px rgba(124, 58, 237, 0.65)",
  marginBottom: 14,
};
const SKIP = ["chart_data", "future_estimate"]; // too long for a report
const label = (key) => key.replace(/_/g, " ");

// Turns an agent's result into simple [name, value] rows
function toRows(value, name = "", depth = 0) {
  if (value === null || value === undefined) return [[name, "Not available"]];
  if (Array.isArray(value)) {
    const items = value.slice(0, 5).map((v) => (typeof v === "object" && v ? v.title : v)).filter(Boolean);
    return items.length ? [[name, items.join("; ")]] : [];
  }
  if (typeof value === "object") {
    if (depth > 2) return [];
    return Object.entries(value)
      .filter(([key]) => !SKIP.includes(key))
      .flatMap(([key, v]) => toRows(v, name ? `${name}: ${label(key)}` : label(key), depth + 1));
  }
  if (typeof value === "boolean") return [[name, value ? "Yes" : "No"]];
  return [[name, String(value)]];
}

function Table({ head, rows }) {
  return (
    <table style={table}>
      <thead>
        <tr>{head.map((h) => <th key={h} style={cell}>{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>{row.map((v, j) => <td key={j} style={cell}>{v}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

export default function SupervisorReport({ output }) {
  const reportRef = useRef(null);
  const { report, log } = output;
  const sections = Object.entries(report.sections);
  const riskOk = report.sections.risk?.status === "ok";

  function downloadPdf() {
    const win = window.open("", "_blank");
    if (!win) {
      window.alert("Please allow pop-ups for this site, then click again.");
      return;
    }
    win.document.write(
      `<html><head><title>${report.ticker} research report</title>
      <style>body{font-family:Arial;font-size:12px;color:#000;padding:20px}
      table{width:100%;border-collapse:collapse}</style></head>
      <body>${reportRef.current.innerHTML}</body></html>`
    );
    win.document.close();
    win.focus();
    win.print();
  }

  return (
    <section className="card">
      <button type="button" style={pdfButton} onClick={downloadPdf}>⬇ Download final report (PDF)</button>

      <div ref={reportRef}>
        <h4>Supervisor report: {report.ticker}</h4>
        <p><strong>Overall status: {report.overall_status}</strong></p>

        <div style={box}>
          <h5>Task list</h5>
          <Table
            head={["Agent", "Status", "Attempts", "Message"]}
            rows={sections.map(([, s]) => [
              s.agent,
              s.status === "ok" ? "Completed" : "Incomplete",
              s.attempts,
              s.status === "ok" ? "Result checked" : `Could not be completed: ${s.reason}`,
            ])}
          />
        </div>

        {sections.filter(([, s]) => s.status === "ok").map(([name, s]) => (
          <div key={name} style={box}>
            <h5>{s.agent}</h5>
            <Table head={["Measure", "Result"]} rows={toRows(s.result)} />
          </div>
        ))}

        <div style={box}>
          <h5>Conflicting findings</h5>
          {!riskOk ? (
            <p>Conflict check could not be done because the Risk Agent was unavailable.</p>
          ) : report.conflicting_findings.length === 0 ? (
            <p>No conflicts found.</p>
          ) : (
            <ul>{report.conflicting_findings.map((c) => <li key={c}>{c}</li>)}</ul>
          )}
        </div>

        <div style={box}>
          <h5>What the Supervisor did</h5>
          <ol>{log.map((line, i) => <li key={i}>{line}</li>)}</ol>
        </div>

        <p>{report.note}</p>
      </div>
    </section>
  );
}
