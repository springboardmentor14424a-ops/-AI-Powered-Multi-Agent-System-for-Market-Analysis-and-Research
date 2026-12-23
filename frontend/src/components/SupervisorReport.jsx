import { useRef, useState } from "react";
import ReportBase from "./ReportBase";
import ReportExtras, { MarkdownButton } from "./ReportExtras";

const button = {
  background: "linear-gradient(90deg, #7c3aed, #2563eb)",
  color: "#fff",
  border: "none",
  borderRadius: 10,
  padding: "12px 22px",
  fontSize: 15,
  fontWeight: 700,
  cursor: "pointer",
  marginBottom: 14,
};

// The four agents the customer can choose, and the heading each one has in the report
const CHOICES = [
  { key: "fundamental", label: "Fundamental analysis", heading: "Fundamental analysis" },
  { key: "technical", label: "Technical analysis", heading: "Technical analysis" },
  { key: "news", label: "News and sentiment", heading: "News and sentiment" },
  { key: "risk", label: "Risk analysis", heading: "Risk assessment" },
];

const DISCLAIMER =
  "This report is made from the data shown in it and is not investment advice. " +
  "Past prices do not guarantee future results, some data may be missing or out of date, " +
  "and automatic readings can be wrong.";

export default function SupervisorReport({ output }) {
  const wholeRef = useRef(null);
  const ticker = output.report.ticker;
  const aiSummary = output.report.ai_summary;
  const [chosen, setChosen] = useState({ fundamental: true, technical: true, news: true, risk: true });

  // A copy of the report with only the chosen sections, and the disclaimer always included
  function chosenCopy() {
    const copy = wholeRef.current.cloneNode(true);
    copy.querySelectorAll("button, input, label").forEach((el) => el.remove());
    CHOICES.filter((c) => !chosen[c.key]).forEach((c) => {
      copy.querySelectorAll("h5").forEach((h) => {
        if (h.textContent.startsWith(c.heading)) h.parentElement.remove();
      });
    });
    const note = document.createElement("div");
    note.innerHTML = `<h5>Disclaimer and uncertainty</h5><p>${DISCLAIMER}</p>`;
    copy.appendChild(note);
    return copy;
  }

  const chosenForMarkdown = {
    get current() {
      return chosenCopy();
    },
  };

  function downloadPdf() {
    const win = window.open("", "_blank");
    if (!win) {
      window.alert("Please allow pop-ups for this site, then click again.");
      return;
    }
    win.document.write(
      `<html><head><title>${ticker} research report</title>
      <style>body{font-family:Arial;font-size:12px;color:#000;padding:20px}
      table{width:100%;border-collapse:collapse}
      tr,li{break-inside:avoid} h4,h5{break-after:avoid}</style></head>
      <body>${chosenCopy().innerHTML}</body></html>`
    );
    win.document.close();
    win.focus();
    win.print();
  }

  return (
    <div className="whole-report">
      {/* hides the old PDF button, because the buttons below follow the choices */}
      <style>{".whole-report section.card > button { display: none; }"}</style>

      <section className="card">
        <h4>Choose what to include in your downloaded report</h4>
        {CHOICES.map((c) => (
          <label key={c.key} style={{ display: "block", margin: "6px 0" }}>
            <input
              type="checkbox"
              checked={chosen[c.key]}
              onChange={(e) => setChosen({ ...chosen, [c.key]: e.target.checked })}
            />{" "}
            {c.label}
          </label>
        ))}
        <label style={{ display: "block", margin: "6px 0" }}>
          <input type="checkbox" checked disabled /> Disclaimer and uncertainty (always included)
        </label>
        <p className="muted">The disclaimer and uncertainty parts cannot be removed. Your choices change the downloaded files only. The AI summary is always included and covers all agents.</p>
      </section>

      <button type="button" style={button} onClick={downloadPdf}>⬇ Download final report (PDF)</button>
      <MarkdownButton reportRef={chosenForMarkdown} ticker={ticker} style={button} />

      <div ref={wholeRef}>
        <section className="card">
          <h5>AI-generated summary</h5>
          <p>{aiSummary || "The AI summary is not available for this report. Run the research again."}</p>
          <p className="muted">
            Written by AI (Google Gemini) from this report's data. It can contain mistakes,
            so check it against the sections below. It is not investment advice.
          </p>
        </section>
        <ReportBase output={output} />
        <section className="card">
          <ReportExtras report={output.report} />
        </section>
      </div>
    </div>
  );
}
