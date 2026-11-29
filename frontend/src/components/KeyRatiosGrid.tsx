import React, { useState } from "react";
import { IconAlertTriangle, IconCheck, IconCpu } from "./Icons";
import type { KeyRatio, Market } from "../types";

interface KeyRatiosGridProps {
  ratios: KeyRatio[];
  market: Market;
  fiscalCurrency?: string;
  loading?: boolean;
}

export function KeyRatiosGrid({ ratios, market, fiscalCurrency, loading }: KeyRatiosGridProps) {
  const [activeTooltip, setActiveTooltip] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="ratios-card-section loading-skeleton">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">Key Financial Ratios (Real Data)</h3>
            <span className="section-badge-engine">Validated Python Calculation Engine</span>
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
          Financial ratios are being synthesized from company regulatory filings.
        </p>
      </div>
    );
  }

  const formatRatioValue = (ratio: KeyRatio): string => {
    if (ratio.value == null || isNaN(ratio.value)) return "—";

    if (ratio.unit === "%") {
      return `${(ratio.value * 100).toFixed(2)}%`;
    }
    if (ratio.unit === "x") {
      return `${ratio.value.toFixed(2)}x`;
    }
    if (ratio.unit === "currency") {
      const sym = market === "US" ? "$" : "₹";
      return `${sym}${ratio.value.toFixed(2)}`;
    }
    return ratio.value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  };

  const getStatusClass = (status: string) => {
    switch (status) {
      case "healthy":
        return "status-healthy";
      case "caution":
        return "status-caution";
      case "warning":
        return "status-warning";
      default:
        return "status-neutral";
    }
  };

  return (
    <div className="ratios-card-section">
      <div className="section-header-row">
        <div className="section-title-wrap">
          <h3 className="section-title">
            Key Financial Ratios <span className="title-muted">(Real Data)</span>
          </h3>
          <div className="engine-verified-pill">
            <IconCpu size={14} className="engine-icon" />
            <span>Validated Python Calculation Engine</span>
          </div>
        </div>

        {fiscalCurrency && (
          <span className="currency-notice">
            Reporting Currency: <strong>{fiscalCurrency}</strong>
          </span>
        )}
      </div>

      <div className="ratios-grid">
        {ratios.map((r) => {
          const isHealthy = r.status === "healthy";
          const isWarning = r.status === "warning" || r.status === "caution";

          return (
            <div
              key={r.id}
              className={`ratio-stat-card ${getStatusClass(r.status)}`}
              onMouseEnter={() => setActiveTooltip(r.id)}
              onMouseLeave={() => setActiveTooltip(null)}
            >
              <div className="ratio-card-top">
                <span className="ratio-name">{r.name}</span>
                {r.value != null && (
                  <span className={`ratio-indicator-dot ${getStatusClass(r.status)}`} title={r.status}>
                    {isHealthy ? <IconCheck size={12} /> : isWarning ? <IconAlertTriangle size={12} /> : null}
                  </span>
                )}
              </div>

              <div className="ratio-card-value">{formatRatioValue(r)}</div>

              <div className="ratio-card-bottom">
                <span className="ratio-formula">{r.formula || r.category}</span>
              </div>

              {activeTooltip === r.id && r.explanation && (
                <div className="ratio-hover-tooltip" role="tooltip">
                  <div className="tooltip-title">{r.name}</div>
                  <p className="tooltip-body">{r.explanation}</p>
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
