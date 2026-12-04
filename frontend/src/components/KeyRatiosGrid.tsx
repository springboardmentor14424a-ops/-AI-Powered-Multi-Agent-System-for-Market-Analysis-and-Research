import React, { useState } from "react";
import { IconAlertTriangle, IconCheck, IconCpu } from "./Icons";
import type { KeyRatio, Market } from "../types";

interface KeyRatiosGridProps {
  ratios: KeyRatio[];
  market: Market;
  stance?: string;
  score?: number;
  asOf?: string | null;
  loading?: boolean;
}

function ratioStatus(ratio: KeyRatio): "healthy" | "caution" | "warning" | "neutral" {
  const v = ratio.value;
  if (v == null || isNaN(v)) return "neutral";
  const name = ratio.name.toLowerCase();
  if (name.includes("revenue growth")) return v > 0.1 ? "healthy" : v > 0 ? "neutral" : "warning";
  if (name.includes("margin")) return v > 0.15 ? "healthy" : v > 0.05 ? "neutral" : v >= 0 ? "caution" : "warning";
  if (name.includes("roe")) return v > 0.15 ? "healthy" : v > 0.08 ? "neutral" : "warning";
  if (name.includes("roa")) return v > 0.08 ? "healthy" : v > 0.03 ? "neutral" : "caution";
  if (name.includes("debt-to-equity")) return v < 0.5 ? "healthy" : v < 1.5 ? "neutral" : "warning";
  if (name.includes("liabilities-to-assets")) return v < 0.6 ? "healthy" : v < 0.8 ? "caution" : "warning";
  if (name.includes("free cash flow")) return v > 0 ? "healthy" : "warning";
  if (name.includes("p/e")) return v > 0 && v < 25 ? "healthy" : v >= 30 ? "caution" : v <= 0 ? "warning" : "neutral";
  return "neutral";
}

export function KeyRatiosGrid({
  ratios,
  stance,
  score,
  asOf,
  loading,
}: KeyRatiosGridProps) {
  const [activeTooltip, setActiveTooltip] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="ratios-card-section loading-skeleton">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Key Financial Ratios</h3>
            <span className="section-badge-engine">Python Fundamental Agent</span>
          </div>
        </div>
        <div className="ratios-grid">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
            <div key={n} className="ratio-stat-card skeleton-card">
              <div className="skeleton-line short" />
              <div className="skeleton-line large" />
              <div className="skeleton-line medium" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (!ratios || ratios.length === 0) {
    return (
      <div className="ratios-card-section empty">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Key Financial Ratios</h3>
            <span className="section-badge-engine">Python Fundamental Agent</span>
          </div>
        </div>
        <p className="empty-notice">
          No scoreable fundamental ratios were returned for this security.
        </p>
      </div>
    );
  }

  return (
    <div className="ratios-card-section">
      <div className="section-header-row">
        <div className="section-title-wrap">
          <h3 className="section-title">
            Key Financial Ratios <span className="title-muted">(Fundamental Agent)</span>
          </h3>
          <div className="engine-verified-pill">
            <IconCpu size={14} className="engine-icon" />
            <span>
              {stance ? `${stance} (${score != null ? (score >= 0 ? `+${score.toFixed(2)}` : score.toFixed(2)) : "—"})` : "Validated Calculation Engine"}
              {asOf ? ` · FY ${asOf}` : ""}
            </span>
          </div>
        </div>
      </div>

      <div className="ratios-grid">
        {ratios.map((r) => {
          const status = ratioStatus(r);
          const isHealthy = status === "healthy";
          const isWarning = status === "warning" || status === "caution";

          return (
            <div
              key={r.name}
              className={`ratio-stat-card status-${status}`}
              onMouseEnter={() => setActiveTooltip(r.name)}
              onMouseLeave={() => setActiveTooltip(null)}
            >
              <div className="ratio-card-top">
                <span className="ratio-name">{r.name}</span>
                {r.value != null && (
                  <span className={`ratio-indicator-dot status-${status}`} title={status}>
                    {isHealthy ? <IconCheck size={12} /> : isWarning ? <IconAlertTriangle size={12} /> : null}
                  </span>
                )}
              </div>

              <div className="ratio-card-value">{r.formatted || "—"}</div>

              <div className="ratio-card-bottom">
                <span className="ratio-formula">{r.category} · {r.formula}</span>
              </div>

              {activeTooltip === r.name && r.description && (
                <div className="ratio-hover-tooltip" role="tooltip">
                  <div className="tooltip-title">{r.name}</div>
                  <p className="tooltip-body">{r.description}</p>
                  {r.formula && <div className="tooltip-formula">Formula: {r.formula}</div>}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
