import { useState } from "react";

// Buttons that scroll to a section of the stock panel.
// Each button looks for the heading that starts with the given words.
const SECTIONS = [
  { label: "Price", heading: "Latest 10 trading days" },
  { label: "Financials", heading: "Financial statements" },
  { label: "Fundamental", heading: "Fundamental analysis" },
  { label: "Technical", heading: "Technical analysis" },
  { label: "News", heading: "News and sentiment" },
];

export default function JumpButtons() {
  const [active, setActive] = useState(""); // the button that was clicked last

  function jumpTo(event, section) {
    // Search only inside the stock panel that holds these buttons
    const panel = event.currentTarget.closest("section");
    const target = [...panel.querySelectorAll("h3, h4")].find((el) =>
      el.textContent.startsWith(section.heading)
    );
    if (!target) return; // that section has not finished loading yet
    setActive(section.label);
    target.style.scrollMarginTop = "80px"; // keeps the heading below the button bar
    target.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div
      style={{
        position: "sticky",
        top: 8,
        zIndex: 20,
        display: "flex",
        flexWrap: "wrap",
        gap: 6,
        padding: 6,
        margin: "12px 0",
        background: "#f3f1ff",
        border: "1px solid #e0dcff",
        borderRadius: 16,
        boxShadow: "0 4px 14px rgba(79, 70, 229, 0.10)",
      }}
    >
      {SECTIONS.map((s) => {
        const selected = active === s.label;
        return (
          <button
            key={s.label}
            type="button"
            onClick={(e) => jumpTo(e, s)}
            style={{
              flex: "1 1 auto",
              padding: "9px 16px",
              border: "none",
              borderRadius: 12,
              cursor: "pointer",
              fontSize: 14,
              fontWeight: 600,
              color: selected ? "#ffffff" : "#4338ca",
              background: selected ? "linear-gradient(90deg, #4f46e5, #7c3aed)" : "#ffffff",
            }}
          >
            {s.label}
          </button>
        );
      })}
    </div>
  );
}
