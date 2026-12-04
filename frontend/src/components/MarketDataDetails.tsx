import React, { useState } from "react";
import { IconAlertTriangle, IconCheck } from "./Icons";
import type {
  CompanyProfile,
  DataRetrievalLogItem,
  FinancialsResponse,
  PriceHistoryResponse,
  StatementSheet,
} from "../types";

interface MarketDataDetailsProps {
  profile: CompanyProfile | null;
  pricesData: PriceHistoryResponse | null;
  financials: FinancialsResponse | null;
  retrievals: DataRetrievalLogItem[];
  onRefreshRetrievals: () => void;
  loading?: boolean;
}

function formatStatementVal(v: number | null): string {
  if (v == null || isNaN(v)) return "—";
  return Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(v);
}

export function MarketDataDetails({
  profile,
  pricesData,
  financials,
  retrievals,
  onRefreshRetrievals,
  loading = false,
}: MarketDataDetailsProps) {
  const [tab, setTab] = useState<"validation" | "statements" | "profile" | "log">("validation");
  const [sheetKey, setSheetKey] = useState<"income_statement" | "balance_sheet" | "cash_flow">("income_statement");

  const quality = pricesData?.quality;
  const provenance = pricesData?.provenance;
  const activeSheet: StatementSheet | undefined = financials?.statements?.[sheetKey];

  return (
    <section className="fundamental-trends-card" aria-label="Market Data Quality, Statements & Provenance">
      <div className="trends-card-header">
        <div className="trends-title-group">
          <h4 className="trends-card-title">Market Data Provenance, Validation &amp; Statements</h4>
          <span className="trends-card-subtitle">
            {provenance
              ? `Source: ${provenance.source} · Retrieved: ${provenance.retrieved_at || "offline"}${provenance.from_cache ? " (cached)" : ""}`
              : "OHLCV quality checks, company profile, financial statements, and audit trail"}
          </span>
        </div>

        <div className="trends-tab-buttons">
          <button
            type="button"
            className={`trends-subtab-btn ${tab === "validation" ? "active" : ""}`}
            onClick={() => setTab("validation")}
          >
            OHLCV Validation {quality ? `(${quality.status.toUpperCase()})` : ""}
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${tab === "statements" ? "active" : ""}`}
            onClick={() => setTab("statements")}
          >
            Financial Statements
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${tab === "profile" ? "active" : ""}`}
            onClick={() => setTab("profile")}
          >
            Company Profile
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${tab === "log" ? "active" : ""}`}
            onClick={() => {
              setTab("log");
              onRefreshRetrievals();
            }}
          >
            Data Log ({retrievals.length})
          </button>
        </div>
      </div>

      {/* Tab 1: OHLCV Data Validation Checks */}
      {tab === "validation" && (
        <div className="trends-content-panel">
          {!quality ? (
            <p className="empty-subtext">
              {loading ? "Validating price series…" : "Price validation report unavailable."}
            </p>
          ) : (
            <div className="market-validation-wrap">
              <div className="validation-meta-bar">
                <span>
                  Window: <strong>{quality.first_date || "—"}</strong> to <strong>{quality.last_date || "—"}</strong> ({quality.rows} rows)
                </span>
                <span className={`validation-overall-pill status-${quality.status}`}>
                  Status: {quality.status.toUpperCase()}
                </span>
              </div>

              <div className="validation-checks-grid">
                {quality.checks.map((chk) => (
                  <div
                    key={chk.id}
                    className={`validation-check-card ${chk.passed ? "passed" : `failed-${chk.severity}`}`}
                  >
                    <div className="condition-card-top">
                      <span className="condition-indicator-tag">{chk.label}</span>
                      <span className={`condition-status-badge ${chk.passed ? "status-bullish" : chk.severity === "error" ? "status-bearish" : "status-neutral"}`}>
                        {chk.passed ? <IconCheck size={12} /> : <IconAlertTriangle size={12} />}
                        <span>{chk.passed ? "Passed" : `${chk.count} flagged`}</span>
                      </span>
                    </div>
                    <p className="condition-summary">{chk.detail}</p>
                    {chk.examples.length > 0 && (
                      <div className="condition-value-chip">
                        Examples: {chk.examples.join(", ")}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Financial Statements */}
      {tab === "statements" && (
        <div className="trends-content-panel">
          <div className="statement-selector-row">
            {(
              [
                ["income_statement", "Income Statement"],
                ["balance_sheet", "Balance Sheet"],
                ["cash_flow", "Cash Flow"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                className={`trends-subtab-btn ${sheetKey === k ? "active" : ""}`}
                onClick={() => setSheetKey(k)}
              >
                {label}
              </button>
            ))}
          </div>

          {!activeSheet || activeSheet.rows.length === 0 ? (
            <p className="empty-subtext">
              {loading ? "Loading financial statements…" : "This statement is unavailable from the data provider."}
            </p>
          ) : (
            <div className="trends-table-wrapper">
              <table className="trends-data-table">
                <thead>
                  <tr>
                    <th>Line Item</th>
                    {activeSheet.periods.map((p) => (
                      <th key={p}>{p}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {activeSheet.rows.map((r) => (
                    <tr key={r.item}>
                      <td>
                        <strong>{r.item}</strong>
                      </td>
                      {r.values.map((v, i) => (
                        <td key={`${r.item}-${i}`} className="val-cell">
                          {formatStatementVal(v)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {financials && (
            <div className="data-notes-box">
              <span className="data-notes-title">
                Source: {financials.provenance.source} · Retrieved: {financials.provenance.retrieved_at || "—"}
              </span>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Company Profile */}
      {tab === "profile" && (
        <div className="trends-content-panel">
          {!profile ? (
            <p className="empty-subtext">Company profile unavailable.</p>
          ) : (
            <div className="company-profile-panel">
              <div className="profile-meta-grid">
                <div className="tech-metric-card">
                  <span className="tech-metric-label">Company</span>
                  <strong className="tech-metric-value profile-sm">{profile.company_name}</strong>
                  <span className="tech-metric-sub">{profile.symbol} ({profile.exchange || profile.market})</span>
                </div>
                <div className="tech-metric-card">
                  <span className="tech-metric-label">Sector &amp; Industry</span>
                  <strong className="tech-metric-value profile-sm">{profile.sector || "—"}</strong>
                  <span className="tech-metric-sub">{profile.industry || "—"}</span>
                </div>
                <div className="tech-metric-card">
                  <span className="tech-metric-label">Headquarters</span>
                  <strong className="tech-metric-value profile-sm">{profile.country || "—"}</strong>
                  <span className="tech-metric-sub">{profile.city || "—"}</span>
                </div>
                <div className="tech-metric-card">
                  <span className="tech-metric-label">Employees</span>
                  <strong className="tech-metric-value profile-sm">
                    {profile.employees != null ? profile.employees.toLocaleString() : "—"}
                  </strong>
                  <span className="tech-metric-sub">Currency: {profile.currency || "—"}</span>
                </div>
              </div>

              {profile.summary && <p className="company-summary-copy">{profile.summary}</p>}

              {profile.notes?.length > 0 && (
                <div className="data-notes-box">
                  <ul>
                    {profile.notes.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 4: Retrieval Audit Log */}
      {tab === "log" && (
        <div className="trends-content-panel">
          {retrievals.length === 0 ? (
            <p className="empty-subtext">No data retrievals recorded for your session yet.</p>
          ) : (
            <div className="trends-table-wrapper">
              <table className="trends-data-table">
                <thead>
                  <tr>
                    <th>Security</th>
                    <th>Dataset</th>
                    <th>Source</th>
                    <th>Retrieved At (UTC)</th>
                    <th>Rows</th>
                    <th>Quality</th>
                  </tr>
                </thead>
                <tbody>
                  {retrievals.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.ticker}</strong> <span className="muted-tag">({item.market})</span>
                      </td>
                      <td>{item.dataset}</td>
                      <td>
                        {item.source}
                        {item.from_cache ? " (cached)" : ""}
                      </td>
                      <td className="val-cell">{item.retrieved_at || "—"}</td>
                      <td className="val-cell">{item.rows ?? "—"}</td>
                      <td>{item.quality_status || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <div className="technical-disclaimer-bar">
        <IconAlertTriangle size={15} />
        <span>
          Third-party market prices and financial statements may be delayed, adjusted, or incomplete
          and cannot be guaranteed 100% accurate. Use the validation checks above to review flagged anomalies.
        </span>
      </div>
    </section>
  );
}
