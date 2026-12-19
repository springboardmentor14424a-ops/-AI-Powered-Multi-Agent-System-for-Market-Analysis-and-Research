import React, { useMemo, useState } from "react";

const ALL_AGENTS = ["technical", "fundamental", "news", "risk"];

function formatDetailsCell(details) {
  if (!details || details === "—") return "—";
  if (typeof details === "object") {
    return details.one_liner || JSON.stringify(details);
  }
  const trimmed = String(details).trim();
  if (trimmed.startsWith("{") && trimmed.includes("one_liner")) {
    const match = trimmed.match(/['"]one_liner['"]\s*:\s*['"](.+?)['"](?:,|})/);
    if (match?.[1]) return match[1];
  }
  return trimmed;
}

function StatusBadge({ status }) {
  const normalized = (status || "pending").toLowerCase();
  const palette =
    normalized === "completed"
      ? { bg: "#dcfce7", fg: "#166534", border: "#86efac" }
      : normalized.includes("cache") || normalized.includes("partial")
      ? { bg: "#fef9c3", fg: "#854d0e", border: "#fde047" }
      : { bg: "#fee2e2", fg: "#991b1b", border: "#fca5a5" };

  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        padding: "0.2rem 0.55rem",
        borderRadius: "999px",
        fontSize: "0.75rem",
        fontWeight: 700,
        background: palette.bg,
        color: palette.fg,
        border: `1px solid ${palette.border}`,
        textTransform: "capitalize",
      }}
    >
      {status || "pending"}
    </span>
  );
}

export default function SupervisorAgentView({
  defaultTicker = "TCS",
  defaultMarket = "NSE",
  apiBaseUrl = "http://localhost:8001",
  token = "",
  onOutputsReady,
}) {
  const [ticker, setTicker] = useState(defaultTicker);
  const [market, setMarket] = useState(defaultMarket);
  const [selectedAgents, setSelectedAgents] = useState(ALL_AGENTS);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [inspectedAgent, setInspectedAgent] = useState(null);
  const [copied, setCopied] = useState(false);

  function toggleAgent(agent) {
    setSelectedAgents((prev) => {
      if (prev.includes(agent)) {
        return prev.length > 1 ? prev.filter((a) => a !== agent) : prev;
      }
      return [...prev, agent];
    });
  }

  async function handleRunSupervisor(e) {
    e.preventDefault();
    if (!ticker.trim()) return;

    setLoading(true);
    setError("");
    setInspectedAgent(null);
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;

      const res = await fetch(`${apiBaseUrl}/orchestrate/run`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ticker: ticker.trim().toUpperCase(),
          market: (market || "NSE").trim().toUpperCase(),
          requested_agents: selectedAgents,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Supervisor orchestration failed");
      }

      setResult(data);
      if (typeof onOutputsReady === "function" && data.outputs) {
        onOutputsReady(data.outputs);
      }
    } catch (err) {
      setError(err.message || "Unexpected error");
    } finally {
      setLoading(false);
    }
  }

  const tableRows = result?.output_table || [];
  const planSteps = result?.plan || [];
  const progress = result?.progress || {};
  const validation = result?.validation || {};
  const requestInfo = result?.request || {};
  const outputs = result?.outputs || {};

  const kpis = useMemo(() => {
    const total = tableRows.length;
    const completed = tableRows.filter((r) => r.status === "completed").length;
    const validCount = tableRows.filter((r) => r.valid).length;
    const missingTotal = tableRows.reduce(
      (acc, r) => acc + (r.missing_keys && r.missing_keys !== "None" ? r.missing_keys.split(",").length : 0),
      0
    );
    return { total, completed, validCount, missingTotal };
  }, [tableRows]);

  function handleExportCsv() {
    if (!tableRows.length) return;
    const headers = ["agent", "status", "valid", "primary_signal", "details", "missing_keys", "source"];
    const escape = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`;
    const csv = [
      headers.join(","),
      ...tableRows.map((row) => headers.map((h) => escape(row[h])).join(",")),
    ].join("\n");

    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `supervisor_${ticker.toUpperCase()}_${market}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleCopyJson() {
    if (!result) return;
    await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  const stages = [
    { id: 1, label: "Understand", done: Boolean(requestInfo.ticker) },
    { id: 2, label: "Plan", done: planSteps.length > 0 },
    { id: 3, label: "Dispatch", done: Object.keys(outputs).length > 0 },
    { id: 4, label: "Track", done: Object.keys(progress).length > 0 },
    { id: 5, label: "Validate", done: tableRows.length > 0 },
  ];

  return (
    <section
      className="stockens-card"
      style={{ padding: "1.5rem", marginBottom: "2rem", borderRadius: "16px" }}
    >
      {/* Header + Controls */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "1rem",
          marginBottom: "1.25rem",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontSize: "1.25rem" }}>🎛️</span>
            <h3 style={{ margin: 0, fontSize: "1.15rem", fontWeight: 800 }}>
              Supervisor Agent Desk
            </h3>
            <span
              style={{
                fontSize: "0.72rem",
                fontWeight: 700,
                padding: "0.2rem 0.55rem",
                borderRadius: "999px",
                background: "var(--bg-subtle)",
                border: "1px solid var(--border-soft)",
              }}
            >
              LangGraph
            </span>
          </div>
          <p style={{ margin: "0.25rem 0 0", fontSize: "0.84rem", opacity: 0.75 }}>
            Orchestrates agent dispatch, tracks execution state, and validates structured schemas.
          </p>
        </div>

        <form
          onSubmit={handleRunSupervisor}
          style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}
        >
          <input
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            placeholder="Ticker"
            style={{
              width: "110px",
              padding: "0.55rem 0.75rem",
              borderRadius: "10px",
              border: "1px solid var(--border-soft)",
              background: "var(--bg-subtle)",
              color: "var(--text-main)",
              fontWeight: 600,
            }}
          />
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            style={{
              padding: "0.55rem 0.75rem",
              borderRadius: "10px",
              border: "1px solid var(--border-soft)",
              background: "var(--bg-subtle)",
              color: "var(--text-main)",
              fontWeight: 600,
            }}
          >
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: "0.58rem 1.1rem",
              borderRadius: "10px",
              border: "none",
              background: "linear-gradient(135deg, #4f46e5, #6366f1)",
              color: "#fff",
              fontWeight: 700,
              cursor: loading ? "not-allowed" : "pointer",
              opacity: loading ? 0.7 : 1,
            }}
          >
            {loading ? "Orchestrating…" : "Run Supervisor"}
          </button>
        </form>
      </div>

      {/* Agent Dispatch Chips */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.45rem",
          alignItems: "center",
          marginBottom: "1.25rem",
        }}
      >
        <span style={{ fontSize: "0.78rem", fontWeight: 700, opacity: 0.7, marginRight: "0.25rem" }}>
          Dispatch Scope:
        </span>
        {ALL_AGENTS.map((agent) => {
          const active = selectedAgents.includes(agent);
          return (
            <button
              key={agent}
              type="button"
              onClick={() => toggleAgent(agent)}
              style={{
                padding: "0.32rem 0.75rem",
                borderRadius: "999px",
                fontSize: "0.78rem",
                fontWeight: 700,
                textTransform: "capitalize",
                cursor: "pointer",
                border: active ? "1px solid #4f46e5" : "1px solid var(--border-soft)",
                background: active ? "rgba(79, 70, 229, 0.12)" : "var(--bg-subtle)",
                color: active ? "#4f46e5" : "var(--text-main)",
              }}
            >
              {active ? "✓ " : "+ "}
              {agent}
            </button>
          );
        })}
      </div>

      {/* 5-Stage Graph Rail */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
          gap: "0.5rem",
          marginBottom: "1.25rem",
        }}
      >
        {stages.map((st) => (
          <div
            key={st.id}
            style={{
              padding: "0.6rem 0.75rem",
              borderRadius: "10px",
              border: st.done ? "1px solid rgba(79, 70, 229, 0.35)" : "1px solid var(--border-soft)",
              background: st.done ? "rgba(79, 70, 229, 0.06)" : "var(--bg-subtle)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              fontSize: "0.8rem",
              fontWeight: 700,
            }}
          >
            <span>
              {st.id}. {st.label}
            </span>
            <span style={{ color: st.done ? "#16a34a" : "#94a3b8" }}>
              {st.done ? "●" : "○"}
            </span>
          </div>
        ))}
      </div>

      {error && (
        <div
          style={{
            background: "#fef2f2",
            border: "1px solid #fecaca",
            color: "#991b1b",
            padding: "0.8rem 1rem",
            borderRadius: "10px",
            fontSize: "0.85rem",
            marginBottom: "1rem",
          }}
        >
          {error}
        </div>
      )}

      {result && (
        <>
          {/* KPI Strip */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
              gap: "0.75rem",
              marginBottom: "1.25rem",
            }}
          >
            {[
              { label: "Agents Dispatched", value: kpis.total },
              { label: "Completed", value: `${kpis.completed}/${kpis.total}` },
              { label: "Schema Valid", value: `${kpis.validCount}/${kpis.total}` },
              { label: "Missing Keys", value: kpis.missingTotal },
            ].map((item) => (
              <div
                key={item.label}
                style={{
                  padding: "0.85rem 1rem",
                  borderRadius: "12px",
                  border: "1px solid var(--border-soft)",
                  background: "var(--bg-subtle)",
                }}
              >
                <div style={{ fontSize: "0.74rem", opacity: 0.7, fontWeight: 600 }}>
                  {item.label}
                </div>
                <div style={{ fontSize: "1.25rem", fontWeight: 800, marginTop: "0.2rem" }}>
                  {item.value}
                </div>
              </div>
            ))}
          </div>

          {/* Tasks 1, 2 & 4 Cards */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
              gap: "0.85rem",
              marginBottom: "1.25rem",
            }}
          >
            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Request Understanding
              </div>
              <div style={{ fontSize: "0.84rem" }}>
                Target: <strong>{requestInfo.ticker || "—"}</strong> ·{" "}
                <span>{requestInfo.market || "—"}</span>
              </div>
              <div style={{ fontSize: "0.78rem", opacity: 0.75, marginTop: "0.35rem" }}>
                Scope: {(requestInfo.requested_agents || []).join(", ") || "—"}
              </div>
            </div>

            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Execution Plan
              </div>
              <ol style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.8rem", lineHeight: 1.55 }}>
                {planSteps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>

            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Progress Tracker
              </div>
              <div style={{ fontSize: "0.8rem", fontWeight: 700, marginBottom: "0.4rem" }}>
                {progress._summary || "Tracked"}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                {Object.entries(progress)
                  .filter(([k]) => !k.startsWith("_"))
                  .map(([agent, status]) => (
                    <div
                      key={agent}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        fontSize: "0.8rem",
                      }}
                    >
                      <span style={{ textTransform: "capitalize" }}>{agent}</span>
                      <StatusBadge status={status} />
                    </div>
                  ))}
              </div>
            </div>
          </div>

          {/* Task 5: Validated Outputs Table */}
          <div
            style={{
              border: "1px solid var(--border-soft)",
              borderRadius: "12px",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.85rem 1rem",
                background: "var(--bg-subtle)",
                borderBottom: "1px solid var(--border-soft)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.92rem" }}>
                Outputs Summary (Click a row to inspect payload)
              </div>
              <div style={{ display: "flex", gap: "0.45rem" }}>
                <button
                  type="button"
                  onClick={handleCopyJson}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: "8px",
                    border: "1px solid var(--border-soft)",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontSize: "0.76rem",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  {copied ? "Copied JSON" : "Copy JSON"}
                </button>
                <button
                  type="button"
                  onClick={handleExportCsv}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: "8px",
                    border: "1px solid var(--border-soft)",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontSize: "0.76rem",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Export CSV
                </button>
              </div>
            </div>

            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.83rem" }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-soft)" }}>
                    {["Agent", "Status", "Valid", "Primary Signal", "Details", "Missing Keys", "Source"].map(
                      (h) => (
                        <th key={h} style={{ padding: "0.7rem 0.85rem", fontWeight: 700, whiteSpace: "nowrap" }}>
                          {h}
                        </th>
                      )
                    )}
                  </tr>
                </thead>
                <tbody>
                  {tableRows.map((row) => {
                    const isSelected = inspectedAgent === row.agent;
                    return (
                      <tr
                        key={row.agent}
                        onClick={() => setInspectedAgent(isSelected ? null : row.agent)}
                        style={{
                          borderTop: "1px solid var(--border-soft)",
                          cursor: "pointer",
                          background: isSelected ? "rgba(79, 70, 229, 0.08)" : "transparent",
                        }}
                      >
                        <td style={{ padding: "0.7rem 0.85rem", fontWeight: 700, textTransform: "capitalize" }}>
                          {row.agent}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem" }}>
                          <StatusBadge status={row.status} />
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem", fontWeight: 700 }}>
                          {row.valid ? "✓ Yes" : "✕ No"}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem", fontWeight: 600 }}>
                          {row.primary_signal}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem", maxWidth: "280px" }}>
                          {formatDetailsCell(row.details)}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem" }}>{row.missing_keys}</td>
                        <td style={{ padding: "0.7rem 0.85rem", fontSize: "0.78rem", opacity: 0.8 }}>
                          {row.source}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Payload Inspector Drawer */}
          {inspectedAgent && (
            <div
              style={{
                marginTop: "1rem",
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: "0.5rem",
                }}
              >
                <strong style={{ textTransform: "capitalize" }}>
                  Payload Inspector — {inspectedAgent}
                </strong>
                <button
                  type="button"
                  onClick={() => setInspectedAgent(null)}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Close ✕
                </button>
              </div>
              <div style={{ fontSize: "0.78rem", opacity: 0.8, marginBottom: "0.5rem" }}>
                Validation: {JSON.stringify(validation[inspectedAgent] || {})}
              </div>
              <pre
                style={{
                  margin: 0,
                  maxHeight: "260px",
                  overflow: "auto",
                  fontSize: "0.76rem",
                  padding: "0.75rem",
                  borderRadius: "8px",
                  background: "#0f172a",
                  color: "#e2e8f0",
                }}
              >
                {JSON.stringify(outputs[inspectedAgent] || {}, null, 2)}
              </pre>
            </div>
          )}
        </>
      )}
    </section>
  );
}