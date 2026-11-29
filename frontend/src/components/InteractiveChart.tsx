import React, { useMemo, useState } from "react";
import type { Market, PricePoint, TechnicalIndicator } from "../types";

interface InteractiveChartProps {
  rows: PricePoint[];
  market: Market;
  period: string;
  onPeriodChange: (p: string) => void;
  loading?: boolean;
}

const AVAILABLE_PERIODS = [
  { label: "1M", value: "1 month" },
  { label: "3M", value: "3 months" },
  { label: "6M", value: "6 months" },
  { label: "1Y", value: "1 year" },
  { label: "5Y", value: "5 years" },
];

const INDICATOR_CONFIG: Record<TechnicalIndicator, { label: string; color: string; defaultOn?: boolean }> = {
  "SMA 20": { label: "SMA 20", color: "#10b981", defaultOn: true },
  "SMA 50": { label: "SMA 50", color: "#f59e0b", defaultOn: true },
  "SMA 200": { label: "SMA 200", color: "#6366f1" },
  "EMA 12": { label: "EMA 12", color: "#ec4899" },
  "EMA 26": { label: "EMA 26", color: "#8b5cf6" },
  "EMA 50": { label: "EMA 50", color: "#14b8a6" },
  "RSI (14)": { label: "RSI (14)", color: "#eab308" },
  "MACD": { label: "MACD", color: "#06b6d4" },
};

function calculateSMA(data: number[], windowSize: number): (number | null)[] {
  const result: (number | null)[] = [];
  for (let i = 0; i < data.length; i++) {
    if (i < windowSize - 1) {
      result.push(null);
    } else {
      let sum = 0;
      for (let j = 0; j < windowSize; j++) {
        sum += data[i - j];
      }
      result.push(sum / windowSize);
    }
  }
  return result;
}

function calculateEMA(data: number[], windowSize: number): (number | null)[] {
  const result: (number | null)[] = [];
  const k = 2 / (windowSize + 1);
  let prevEma: number | null = null;

  for (let i = 0; i < data.length; i++) {
    if (i < windowSize - 1) {
      result.push(null);
    } else if (i === windowSize - 1) {
      let sum = 0;
      for (let j = 0; j < windowSize; j++) {
        sum += data[j];
      }
      prevEma = sum / windowSize;
      result.push(prevEma);
    } else {
      prevEma = data[i] * k + (prevEma as number) * (1 - k);
      result.push(prevEma);
    }
  }
  return result;
}

function calculateRSI(data: number[], windowSize = 14): (number | null)[] {
  const rsi: (number | null)[] = [];
  if (data.length < windowSize + 1) {
    return data.map(() => null);
  }

  const gains: number[] = [];
  const losses: number[] = [];

  for (let i = 1; i < data.length; i++) {
    const diff = data[i] - data[i - 1];
    gains.push(Math.max(0, diff));
    losses.push(Math.max(0, -diff));
  }

  let avgGain = gains.slice(0, windowSize).reduce((a, b) => a + b, 0) / windowSize;
  let avgLoss = losses.slice(0, windowSize).reduce((a, b) => a + b, 0) / windowSize;

  for (let i = 0; i < windowSize; i++) {
    rsi.push(null);
  }

  const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
  rsi.push(100 - 100 / (1 + rs));

  for (let i = windowSize; i < gains.length; i++) {
    avgGain = (avgGain * (windowSize - 1) + gains[i]) / windowSize;
    avgLoss = (avgLoss * (windowSize - 1) + losses[i]) / windowSize;
    const curRs = avgLoss === 0 ? 100 : avgGain / avgLoss;
    rsi.push(100 - 100 / (1 + curRs));
  }

  return rsi;
}

export function InteractiveChart({
  rows,
  market,
  period,
  onPeriodChange,
  loading = false,
}: InteractiveChartProps) {
  const [activeOverlays, setActiveOverlays] = useState<Set<TechnicalIndicator>>(
    new Set(["SMA 20", "SMA 50"])
  );
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const toggleOverlay = (indicator: TechnicalIndicator) => {
    setActiveOverlays((prev) => {
      const next = new Set(prev);
      if (next.has(indicator)) {
        next.delete(indicator);
      } else {
        next.add(indicator);
      }
      return next;
    });
  };

  const validRows = useMemo(() => rows.filter((r) => r.close != null && !isNaN(r.close)), [rows]);
  const closePrices = useMemo(() => validRows.map((r) => r.close), [validRows]);

  const indicators = useMemo(() => {
    if (closePrices.length === 0) return {};
    return {
      "SMA 20": calculateSMA(closePrices, 20),
      "SMA 50": calculateSMA(closePrices, 50),
      "SMA 200": calculateSMA(closePrices, 200),
      "EMA 12": calculateEMA(closePrices, 12),
      "EMA 26": calculateEMA(closePrices, 26),
      "EMA 50": calculateEMA(closePrices, 50),
      "RSI (14)": calculateRSI(closePrices, 14),
    };
  }, [closePrices]);

  // Chart Dimensions
  const W = 900;
  const H = 340;
  const padLeft = 60;
  const padRight = 30;
  const padTop = 20;
  const padBottom = 40;
  const chartW = W - padLeft - padRight;
  const chartH = H - padTop - padBottom;

  const minPrice = useMemo(() => (closePrices.length ? Math.min(...closePrices) * 0.98 : 0), [closePrices]);
  const maxPrice = useMemo(() => (closePrices.length ? Math.max(...closePrices) * 1.02 : 100), [closePrices]);
  const maxVolume = useMemo(
    () => (validRows.length ? Math.max(...validRows.map((r) => r.volume || 0)) : 1),
    [validRows]
  );

  const getX = (idx: number) => {
    if (validRows.length <= 1) return padLeft;
    return padLeft + (idx / (validRows.length - 1)) * chartW;
  };

  const getY = (val: number) => {
    if (maxPrice === minPrice) return padTop + chartH / 2;
    return padTop + chartH - ((val - minPrice) / (maxPrice - minPrice)) * chartH;
  };

  // Build SVG path for main price line
  const pricePath = useMemo(() => {
    if (validRows.length < 2) return "";
    return validRows
      .map((r, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(r.close).toFixed(1)}`)
      .join(" ");
  }, [validRows, minPrice, maxPrice]);

  const areaPath = useMemo(() => {
    if (validRows.length < 2) return "";
    const firstX = getX(0).toFixed(1);
    const lastX = getX(validRows.length - 1).toFixed(1);
    const bottomY = (padTop + chartH).toFixed(1);
    return `${pricePath} L ${lastX} ${bottomY} L ${firstX} ${bottomY} Z`;
  }, [pricePath, validRows.length]);

  // Build SVG path for overlay lines
  const buildOverlayPath = (series: (number | null)[]) => {
    let path = "";
    let started = false;
    for (let i = 0; i < series.length; i++) {
      const v = series[i];
      if (v == null) {
        started = false;
        continue;
      }
      const x = getX(i).toFixed(1);
      const y = getY(v).toFixed(1);
      path += started ? ` L ${x} ${y}` : ` M ${x} ${y}`;
      started = true;
    }
    return path;
  };

  // Mouse hover event
  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (validRows.length === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const mouseX = ((e.clientX - rect.left) / rect.width) * W;
    const boundedX = Math.max(padLeft, Math.min(padLeft + chartW, mouseX));
    const ratio = (boundedX - padLeft) / chartW;
    const idx = Math.round(ratio * (validRows.length - 1));
    setHoverIndex(idx);
  };

  const activePoint = hoverIndex != null && validRows[hoverIndex] ? validRows[hoverIndex] : validRows[validRows.length - 1];
  const currencySym = market === "US" ? "$" : "₹";

  return (
    <div className="interactive-chart-container">
      {/* Chart Top Header: Title, Range Selectors */}
      <div className="chart-header-row">
        <div className="chart-title-group">
          <h3 className="chart-title">Price History &amp; Trend Dynamics</h3>
          <span className="chart-count-muted">
            {validRows.length} Trading Sessions
          </span>
        </div>

        <div className="chart-period-selectors">
          {AVAILABLE_PERIODS.map((p) => {
            const isSelected = period.toLowerCase() === p.value.toLowerCase() || period === p.label;
            return (
              <button
                key={p.label}
                type="button"
                className={`chart-period-btn ${isSelected ? "selected" : ""}`}
                onClick={() => onPeriodChange(p.value)}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* SVG Canvas Area */}
      <div className="chart-svg-wrapper">
        {loading && <div className="chart-loading-overlay">Loading historical price dynamics…</div>}

        {validRows.length > 1 ? (
          <svg
            className="price-svg-canvas"
            viewBox={`0 0 ${W} ${H}`}
            preserveAspectRatio="none"
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverIndex(null)}
          >
            <defs>
              <linearGradient id="chartGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#10b981" stopOpacity="0.28" />
                <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
              </linearGradient>
            </defs>

            {/* Gridlines */}
            {[0, 0.25, 0.5, 0.75, 1].map((pct) => {
              const y = padTop + pct * chartH;
              const priceVal = maxPrice - pct * (maxPrice - minPrice);
              return (
                <g key={pct}>
                  <line
                    x1={padLeft}
                    y1={y}
                    x2={padLeft + chartW}
                    y2={y}
                    stroke="var(--border-subtle)"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={padLeft - 10}
                    y={y + 4}
                    textAnchor="end"
                    fill="#64748b"
                    fontSize="11"
                    fontFamily="monospace"
                  >
                    {currencySym}{priceVal.toFixed(1)}
                  </text>
                </g>
              );
            })}

            {/* Volume Histogram (Subtle Bars at bottom) */}
            {validRows.map((r, i) => {
              const x = getX(i);
              const barH = (r.volume / (maxVolume || 1)) * 45;
              const y = padTop + chartH - barH;
              return (
                <rect
                  key={r.date}
                  x={x - 1}
                  y={y}
                  width="2"
                  height={barH}
                  fill="#334155"
                  opacity="0.4"
                />
              );
            })}

            {/* Area Fill */}
            <path d={areaPath} fill="url(#chartGradient)" />

            {/* Main Price Line */}
            <path
              d={pricePath}
              fill="none"
              stroke="#10b981"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {/* Moving Average Overlays */}
            {(["SMA 20", "SMA 50", "SMA 200", "EMA 12", "EMA 26", "EMA 50"] as TechnicalIndicator[]).map(
              (ind) => {
                if (!activeOverlays.has(ind) || !(ind in indicators)) return null;
                const series = indicators[ind as keyof typeof indicators];
                if (!series) return null;
                const path = buildOverlayPath(series);
                return (
                  <path
                    key={ind}
                    d={path}
                    fill="none"
                    stroke={INDICATOR_CONFIG[ind].color}
                    strokeWidth="1.6"
                    strokeDasharray={ind.startsWith("EMA") ? "4 2" : undefined}
                    opacity="0.9"
                  />
                );
              }
            )}

            {/* Hover Crosshair */}
            {hoverIndex != null && validRows[hoverIndex] && (
              <g>
                <line
                  x1={getX(hoverIndex)}
                  y1={padTop}
                  x2={getX(hoverIndex)}
                  y2={padTop + chartH}
                  stroke="#94a3b8"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                <circle
                  cx={getX(hoverIndex)}
                  cy={getY(validRows[hoverIndex].close)}
                  r="4.5"
                  fill="#10b981"
                  stroke="#ffffff"
                  strokeWidth="2"
                />
              </g>
            )}

            {/* X-axis Date Markers */}
            {[0, Math.floor(validRows.length / 2), validRows.length - 1].map((idx) => {
              if (!validRows[idx]) return null;
              return (
                <text
                  key={idx}
                  x={getX(idx)}
                  y={padTop + chartH + 20}
                  textAnchor={idx === 0 ? "start" : idx === validRows.length - 1 ? "end" : "middle"}
                  fill="#64748b"
                  fontSize="11"
                >
                  {validRows[idx].date}
                </text>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty-state">No price data available for the selected timeframe.</div>
        )}

        {/* Hover Floating Data Inspector */}
        {activePoint && (
          <div className="chart-hover-hud">
            <span className="hud-date">{activePoint.date}</span>
            <span className="hud-price">
              Close: <strong>{currencySym}{activePoint.close.toFixed(2)}</strong>
            </span>
            <span className="hud-volume">
              Vol: <strong>{Intl.NumberFormat(undefined, { notation: "compact" }).format(activePoint.volume)}</strong>
            </span>
            {activeOverlays.has("SMA 20") && indicators["SMA 20"] && hoverIndex != null && (
              <span className="hud-indicator" style={{ color: INDICATOR_CONFIG["SMA 20"].color }}>
                SMA20: {indicators["SMA 20"][hoverIndex]?.toFixed(2) ?? "—"}
              </span>
            )}
            {activeOverlays.has("SMA 50") && indicators["SMA 50"] && hoverIndex != null && (
              <span className="hud-indicator" style={{ color: INDICATOR_CONFIG["SMA 50"].color }}>
                SMA50: {indicators["SMA 50"][hoverIndex]?.toFixed(2) ?? "—"}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Technical Indicator Overlay Toggles Bar */}
      <div className="chart-overlays-bar">
        <span className="overlays-label">Technical Overlays:</span>
        <div className="overlays-list">
          {(Object.keys(INDICATOR_CONFIG) as TechnicalIndicator[]).map((ind) => {
            const isToggled = activeOverlays.has(ind);
            const cfg = INDICATOR_CONFIG[ind];
            return (
              <button
                key={ind}
                type="button"
                className={`indicator-toggle-chip ${isToggled ? "active" : ""}`}
                onClick={() => toggleOverlay(ind)}
                style={{
                  borderColor: isToggled ? cfg.color : undefined,
                  backgroundColor: isToggled ? `${cfg.color}18` : undefined,
                }}
              >
                <span
                  className="chip-dot"
                  style={{ backgroundColor: cfg.color }}
                />
                <span className="chip-name">{cfg.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
