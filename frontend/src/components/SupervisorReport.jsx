import { useRef } from "react";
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

export default function SupervisorReport({ output }) {
  const wholeRef = useRef(null);
  const ticker = output.report.ticker;

  // A copy of the report without buttons, for the Markdown file
  const cleanCopy = {
    get current() {
      const copy = wholeRef.current.cloneNode(true);
      copy.querySelectorAll("button").forEach((b) => b.remove());
      return copy;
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
      button{display:none}
      tr,li{break-inside:avoid} h4,h5{break-after:avoid}</style></head>
      <body>${wholeRef.current.innerHTML}</body></html>`
    );
    win.document.close();
    win.focus();
    win.print();
  }

  return (
    <div className="whole-report">
      {/* hides the old PDF button, because the new one includes everything */}
      <style>{".whole-report section.card > button { display: none; }"}</style>

      <button type="button" style={button} onClick={downloadPdf}>⬇ Download final report (PDF)</button>
      <MarkdownButton reportRef={cleanCopy} ticker={ticker} style={button} />

      <div ref={wholeRef}>
        <ReportBase output={output} />
        <section className="card">
          <ReportExtras report={output.report} />
        </section>
      </div>
    </div>
  );
}
