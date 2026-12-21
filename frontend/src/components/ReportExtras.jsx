const box = { padding: "12px 14px", marginBottom: 12, borderRadius: 12, border: "1px solid #e0dcff" };
const cell = { border: "1px solid #ccc", padding: "6px 8px", textAlign: "left", verticalAlign: "top" };

function Table({ head, rows }) {
  return (
    <table style={{ width: "100%", borderCollapse: "collapse" }}>
      <thead><tr>{head.map((h) => <th key={h} style={cell}>{h}</th>)}</tr></thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>{row.map((v, j) => <td key={j} style={{ ...cell, wordBreak: "break-word" }}>{v}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

// All gaps and limits in one place
function Limitations({ report }) {
  const { fundamental, technical, news, risk } = report.sections;
  const items = [];
  const add = (area, text) => { if (text) items.push([area, String(text)]); };

  if (report.company_overview && report.company_overview.status !== "ok") {
    add("Company overview", report.company_overview.reason || "Unavailable");
  }
  Object.values(report.sections)
    .filter((s) => s.status !== "ok")
    .forEach((s) => add(s.agent, `Could not be completed: ${s.reason}`));

  (fundamental?.result?.data_issues || []).forEach((t) => add("Fundamental", t));
  add("Technical", technical?.result?.price_trend?.reason);
  if (technical?.status === "ok") add("Technical", "Indicators describe past prices and do not guarantee future movement.");
  if (news?.status === "ok") add("News", "Sentiment is estimated by counting words, so it can be wrong.");
  add("News", news?.result?.announcements_note);
  (risk?.result?.missing_or_outdated || []).forEach((t) => add("Risk", t));
  (risk?.result?.uncertainty_and_limitations?.limits || []).forEach((t) => add("Risk", t));

  return (
    <div style={box}>
      <h5>Data limitations and uncertainty</h5>
      {items.length ? <Table head={["Area", "Limitation"]} rows={items} /> : <p>No limitations were recorded.</p>}
    </div>
  );
}

// Every source and its time in one table
function Sources({ report }) {
  const rows = [];
  const add = (usedFor, name, url, time) =>
    rows.push([usedFor, name || "Not available", url || "-", time || "Not available"]);

  const o = report.company_overview;
  if (o?.status === "ok") add("Company overview", o.source?.name, o.source?.url, o.source?.retrieved_at);

  const { fundamental, technical, news, risk } = report.sections;
  if (fundamental?.status === "ok") {
    const s = fundamental.result.source;
    add("Fundamental analysis", s?.name, s?.url, s?.retrieved_at);
  }
  if (technical?.status === "ok") add("Technical analysis", technical.result.source, null, technical.result.retrieved_at);
  if (news?.status === "ok") {
    add("News", news.result.source, null, news.result.generated_at);
    add("Company announcements", news.result.announcements_source || "NSE India", null, news.result.generated_at);
  }
  if (risk?.status === "ok") add("Risk assessment", "Results of the other agents", null, risk.result.retrieved_at);

  return (
    <div style={box}>
      <h5>Sources and timestamps</h5>
      <Table head={["Used for", "Source", "Link", "Time"]} rows={rows} />
      <p style={{ fontSize: 11 }}>Links for individual news stories are in the News section.</p>
    </div>
  );
}

// Turns the report on screen into Markdown text
function toMarkdown(node) {
  if (node.nodeType === 3) return node.textContent;
  const tag = node.tagName;
  const inner = () => Array.from(node.childNodes).map(toMarkdown).join("");
  if (tag === "TABLE") {
    const lines = Array.from(node.rows).map(
      (row) => `| ${Array.from(row.cells).map((c) => c.textContent.replace(/\|/g, "/").replace(/\s+/g, " ").trim()).join(" | ")} |`
    );
    if (lines.length) lines.splice(1, 0, `|${" --- |".repeat(node.rows[0].cells.length)}`);
    return `\n${lines.join("\n")}\n\n`;
  }
  if (tag === "STYLE") return "";
  if (tag === "H4") return `# ${inner()}\n\n`;
  if (tag === "H5") return `\n## ${inner()}\n\n`;
  if (tag === "P" || tag === "DIV") return `${inner()}\n\n`;
  if (tag === "LI") return `- ${inner()}\n`;
  if (tag === "UL" || tag === "OL") return `${inner()}\n`;
  if (tag === "SPAN" && ["Fact", "Calculated", "Interpretation"].includes(node.textContent)) return ` [${node.textContent}]`;
  return inner();
}

export function MarkdownButton({ reportRef, ticker, style }) {
  function download() {
    const text = toMarkdown(reportRef.current).replace(/\n{3,}/g, "\n\n");
    const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${ticker}-research-report.md`;
    link.click();
    URL.revokeObjectURL(url);
  }
  return (
    <button type="button" style={{ ...style, marginLeft: 10 }} onClick={download}>⬇ Download Markdown</button>
  );
}

export default function ReportExtras({ report }) {
  return (
    <>
      <Limitations report={report} />
      <Sources report={report} />
    </>
  );
}
