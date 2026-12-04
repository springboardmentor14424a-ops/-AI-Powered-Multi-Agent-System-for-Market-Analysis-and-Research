import React, { useMemo, useState } from "react";
import type { Market, MLTrajectory, PricePoint, TechnicalChartPoint, TechnicalIndicator } from "../types";

interface InteractiveChartProps {
  rows: PricePoint[];
  technicalRows?: TechnicalChartPoint[];
  mlTrajectory?: MLTrajectory | null;
  market: Market;
  period: string;
  onPeriodChange: (p: string) => void;
  loading?: boolean;
  error?: string | null;
}

const AVAILABLE_PERIODS = [
  { label: "1M", value: "1 month" },
  { label: "3M", value: "3 months" },
  { label: "6M", value: "6 months" },
  { label: "1Y", value: "1 year" },
  { label: "5Y", value: "5 years" },
];

const INDICATOR_CONFIG: Record<TechnicalIndicator, { label: string; color: string; group: "overlay" | "subchart" }> = {
  "SMA 20": { label: "SMA 20", color: "#10b981", group: "overlay" },
  "SMA 50": { label: "SMA 50", color: "#f59e0b", group: "overlay" },
  "SMA 200": { label: "SMA 200", color: "#6366f1", group: "overlay" },
  "EMA 12": { label: "EMA 12", color: "#ec4899", group: "overlay" },
  "EMA 26": { label: "EMA 26", color: "#8b5cf6", group: "overlay" },
  "EMA 50": { label: "EMA 50", color: "#14b8a6", group: "overlay" },
  "ML Trajectory": { label: "ML Trajectory", color: "#38bdf8", group: "overlay" },
  "RSI (14)": { label: "RSI (14)", color: "#eab308", group: "subchart" },
  "MACD": { label: "MACD", color: "#06b6d4", group: "subchart" },
  "Volatility (20D)": { label: "Volatility (20D)", color: "#a855f7", group: "subchart" },
};

type OverlayIndicator = "SMA 20" | "SMA 50" | "SMA 200" | "EMA 12" | "EMA 26" | "EMA 50";

const OVERLAY_KEYS: OverlayIndicator[] = ["SMA 20", "SMA 50", "SMA 200", "EMA 12", "EMA 26", "EMA 50"];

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

function calculateEMAEager(data: number[], span: number): number[] {
  const result: number[] = [];
  if (data.length === 0) return result;
  const k = 2 / (span + 1);
  let prev = data[0];
  result.push(prev);
  for (let i = 1; i < data.length; i++) {
    prev = data[i] * k + prev * (1 - k);
    result.push(prev);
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

  const rs0 = avgLoss === 0 ? (avgGain > 0 ? Infinity : 1) : avgGain / avgLoss;
  rsi.push(rs0 === Infinity ? 100 : 100 - 100 / (1 + rs0));

  for (let i = windowSize; i < gains.length; i++) {
    avgGain = (avgGain * (windowSize - 1) + gains[i]) / windowSize;
    avgLoss = (avgLoss * (windowSize - 1) + losses[i]) / windowSize;
    if (avgLoss === 0) {
      rsi.push(avgGain > 0 ? 100 : 50);
    } else {
      const curRs = avgGain / avgLoss;
      rsi.push(100 - 100 / (1 + curRs));
    }
  }

  return rsi;
}

function calculateMACD(data: number[]): {
  macd: (number | null)[];
  signal: (number | null)[];
  hist: (number | null)[];
} {
  if (data.length === 0) return { macd: [], signal: [], hist: [] };
  const ema12 = calculateEMAEager(data, 12);
  const ema26 = calculateEMAEager(data, 26);
  const macdLine = ema12.map((v, i) => v - ema26[i]);
  const signalLine = calculateEMAEager(macdLine, 9);
  const histLine = macdLine.map((v, i) => v - signalLine[i]);
  return { macd: macdLine, signal: signalLine, hist: histLine };
}

function calculateRollingVolatility(data: number[], windowSize = 20): (number | null)[] {
  const result: (number | null)[] = data.map(() => null);
  if (data.length <= windowSize) return result;
  const rets: (number | null)[] = [null];
  for (let i = 1; i < data.length; i++) {
    if (data[i] > 0 && data[i - 1] > 0) {
      rets.push(Math.log(data[i] / data[i - 1]));
    } else {
      rets.push(null);
    }
  }
  for (let i = windowSize; i < data.length; i++) {
    const slice = rets.slice(i - windowSize + 1, i + 1).filter((v): v is number => v != null);
    if (slice.length < 2) continue;
    const mean = slice.reduce((a, b) => a + b, 0) / slice.length;
    const variance = slice.reduce((a, b) => a + (b - mean) ** 2, 0) / (slice.length - 1);
    result[i] = Math.sqrt(variance) * Math.sqrt(252);
  }
  return result;
}

function calculateClientTrajectory(rows: PricePoint[], horizonDays = 20): MLTrajectory | null {
  if (rows.length < 15) return null;
  const lastRow = rows[rows.length - 1];
  const lastClose = lastRow.close;
  if (!(lastClose > 0)) return null;

  // Estimate daily volatility from recent log returns
  const window = rows.slice(-Math.min(rows.length, 60));
  const rets: number[] = [];
  for (let i = 1; i < window.length; i++) {
    if (window[i].close > 0 && window[i - 1].close > 0) {
      rets.push(Math.log(window[i].close / window[i - 1].close));
    }
  }
  const meanRet = rets.length ? rets.reduce((a, b) => a + b, 0) / rets.length : 0;
  const variance =
    rets.length > 1
      ? rets.reduce((a, b) => a + (b - meanRet) ** 2, 0) / (rets.length - 1)
      : 0.0002;
  const sigmaDaily = Math.min(0.1, Math.max(0.005, Math.sqrt(variance)));

  // Damped ridge linear trend on recent log prices
  const n = window.length;
  const xs = window.map((_, i) => i);
  const ys = window.map((r) => Math.log(Math.max(1e-6, r.close)));
  const xMean = (n - 1) / 2;
  const yMean = ys.reduce((a, b) => a + b, 0) / n;
  let num = 0;
  let den = 0;
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - xMean;
    num += dx * (ys[i] - yMean);
    den += dx * dx;
  }
  const slopeDaily = den > 0 ? num / (den + 200) : 0;
  const maxMove = 2.0 * sigmaDaily * Math.sqrt(horizonDays);
  const predLogMove = Math.max(-maxMove, Math.min(maxMove, slopeDaily * horizonDays * 0.65));

  const points: MLTrajectory["points"] = [];
  const cursor = new Date(`${lastRow.date}T00:00:00Z`);
  let step = 0;
  while (step < horizonDays) {
    cursor.setUTCDate(cursor.getUTCDate() + 1);
    const dow = cursor.getUTCDay();
    if (dow === 0 || dow === 6) continue;
    step += 1;
    const frac = step / horizonDays;
    const center = lastClose * Math.exp(predLogMove * frac);
    const bandScale = Math.exp(sigmaDaily * Math.sqrt(step));
    points.push({
      step,
      date: cursor.toISOString().slice(0, 10),
      predicted_close: Number(center.toFixed(4)),
      upper_band: Number((center * bandScale).toFixed(4)),
      lower_band: Number((center / bandScale).toFixed(4)),
    });
  }

  const endClose = points[points.length - 1]?.predicted_close ?? lastClose;
  return {
    horizon_days: horizonDays,
    training_samples: n,
    model: "Damped Log-Trend Projection (Restart backend for scikit-learn Ridge)",
    last_actual_date: lastRow.date,
    last_actual_close: lastClose,
    projected_end_close: endClose,
    projected_return: (endClose / lastClose) - 1,
    points,
    disclaimer:
      "Statistical trajectory from historical prices; not a guaranteed prediction.",
  };
}

function buildLinePath(
  series: (number | null)[],
  getX: (i: number) => number,
  getY: (v: number) => number
): string {
  let path = "";
  let started = false;
  for (let i = 0; i < series.length; i++) {
    const v = series[i];
    if (v == null || isNaN(v)) {
      started = false;
      continue;
    }
    const x = getX(i).toFixed(1);
    const y = getY(v).toFixed(1);
    path += started ? ` L ${x} ${y}` : ` M ${x} ${y}`;
    started = true;
  }
  return path;
}

export function InteractiveChart({
  rows,
  technicalRows,
  mlTrajectory = null,
  market,
  period,
  onPeriodChange,
  loading = false,
  error = null,
}: InteractiveChartProps) {
  const [activeOverlays, setActiveOverlays] = useState<Set<TechnicalIndicator>>(
    new Set(["SMA 20", "SMA 50", "ML Trajectory", "RSI (14)", "MACD"])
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

  const sourceRows = technicalRows && technicalRows.length > 0 ? technicalRows : rows;

  const validRows = useMemo(
    () => sourceRows.filter((r) => r.close != null && !isNaN(r.close)),
    [sourceRows]
  );
  const closePrices = useMemo(() => validRows.map((r) => r.close), [validRows]);

  const effectiveTrajectory = useMemo(() => {
    if (mlTrajectory && Array.isArray(mlTrajectory.points) && mlTrajectory.points.length > 0) {
      return mlTrajectory;
    }
    return calculateClientTrajectory(validRows, 20);
  }, [mlTrajectory, validRows]);

  const showTrajectory =
    activeOverlays.has("ML Trajectory") &&
    effectiveTrajectory != null &&
    effectiveTrajectory.points.length > 0 &&
    validRows.length > 1;

  const mlPoints = showTrajectory ? effectiveTrajectory!.points : [];
  const totalSlots = validRows.length + mlPoints.length;

  const indicators = useMemo(() => {
    if (closePrices.length === 0) return null;
    const hasBackendSeries = validRows.some(
      (r) => "sma20" in r || "ema12" in r || "rsi" in r || "macd" in r
    );
    const macdFallback = calculateMACD(closePrices);
    const pick = (key: keyof TechnicalChartPoint, fallback: () => (number | null)[]) => {
      if (hasBackendSeries && validRows.some((r) => (r as TechnicalChartPoint)[key] !== undefined)) {
        return validRows.map((r) => ((r as TechnicalChartPoint)[key] as number | null | undefined) ?? null);
      }
      return fallback();
    };

    return {
      "SMA 20": pick("sma20", () => calculateSMA(closePrices, 20)),
      "SMA 50": pick("sma50", () => calculateSMA(closePrices, 50)),
      "SMA 200": pick("sma200", () => calculateSMA(closePrices, 200)),
      "EMA 12": pick("ema12", () => calculateEMA(closePrices, 12)),
      "EMA 26": pick("ema26", () => calculateEMA(closePrices, 26)),
      "EMA 50": pick("ema50", () => calculateEMA(closePrices, 50)),
      "RSI (14)": pick("rsi", () => calculateRSI(closePrices, 14)),
      macd: pick("macd", () => macdFallback.macd),
      macdSignal: pick("macd_signal", () => macdFallback.signal),
      macdHist: pick("macd_hist", () => macdFallback.hist),
      volatility20: pick("volatility20", () => calculateRollingVolatility(closePrices, 20)),
    };
  }, [validRows, closePrices]);

  // Main Chart Dimensions
  const W = 900;
  const H = 330;
  const padLeft = 60;
  const padRight = 30;
  const padTop = 20;
  const padBottom = 38;
  const chartW = W - padLeft - padRight;
  const chartH = H - padTop - padBottom;

  // Include active overlay + ML trajectory values in Y-axis range
  const { minPrice, maxPrice } = useMemo(() => {
    if (closePrices.length === 0) return { minPrice: 0, maxPrice: 100 };
    let lo = Math.min(...closePrices);
    let hi = Math.max(...closePrices);
    if (indicators) {
      for (const key of OVERLAY_KEYS) {
        if (!activeOverlays.has(key)) continue;
        for (const val of indicators[key]) {
          if (val != null && !isNaN(val)) {
            if (val < lo) lo = val;
            if (val > hi) hi = val;
          }
        }
      }
    }
    if (showTrajectory) {
      for (const pt of mlPoints) {
        if (pt.lower_band < lo) lo = pt.lower_band;
        if (pt.upper_band > hi) hi = pt.upper_band;
      }
    }
    return { minPrice: lo * 0.985, maxPrice: hi * 1.015 };
  }, [closePrices, indicators, activeOverlays, showTrajectory, mlPoints]);

  const maxVolume = useMemo(
    () => (validRows.length ? Math.max(...validRows.map((r) => r.volume || 0)) : 1),
    [validRows]
  );

  const getX = (idx: number) => {
    if (totalSlots <= 1) return padLeft;
    return padLeft + (idx / (totalSlots - 1)) * chartW;
  };

  const getY = (val: number) => {
    if (maxPrice === minPrice) return padTop + chartH / 2;
    return padTop + chartH - ((val - minPrice) / (maxPrice - minPrice)) * chartH;
  };

  const pricePath = useMemo(() => {
    if (validRows.length < 2) return "";
    return validRows
      .map((r, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(r.close).toFixed(1)}`)
      .join(" ");
  }, [validRows, totalSlots, minPrice, maxPrice]);

  const areaPath = useMemo(() => {
    if (validRows.length < 2) return "";
    const firstX = getX(0).toFixed(1);
    const lastX = getX(validRows.length - 1).toFixed(1);
    const bottomY = (padTop + chartH).toFixed(1);
    return `${pricePath} L ${lastX} ${bottomY} L ${firstX} ${bottomY} Z`;
  }, [pricePath, validRows.length, totalSlots]);

  // Future ML trajectory paths (center line + 1-sigma confidence cone)
  const { trajLinePath, trajConePath } = useMemo(() => {
    if (!showTrajectory || validRows.length === 0 || mlPoints.length === 0) {
      return { trajLinePath: "", trajConePath: "" };
    }
    const anchorIdx = validRows.length - 1;
    const anchorClose = validRows[anchorIdx].close;
    const lineSegs = [`M ${getX(anchorIdx).toFixed(1)} ${getY(anchorClose).toFixed(1)}`];
    const upperPts = [`${getX(anchorIdx).toFixed(1)} ${getY(anchorClose).toFixed(1)}`];
    const lowerPts: string[] = [];

    mlPoints.forEach((pt, k) => {
      const idx = validRows.length + k;
      const x = getX(idx).toFixed(1);
      lineSegs.push(`L ${x} ${getY(pt.predicted_close).toFixed(1)}`);
      upperPts.push(`${x} ${getY(pt.upper_band).toFixed(1)}`);
      lowerPts.unshift(`${x} ${getY(pt.lower_band).toFixed(1)}`);
    });

    return {
      trajLinePath: lineSegs.join(" "),
      trajConePath: `M ${upperPts.join(" L ")} L ${lowerPts.join(" L ")} Z`,
    };
  }, [showTrajectory, validRows, mlPoints, totalSlots, minPrice, maxPrice]);

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (totalSlots === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const mouseX = ((e.clientX - rect.left) / rect.width) * W;
    const boundedX = Math.max(padLeft, Math.min(padLeft + chartW, mouseX));
    const ratio = (boundedX - padLeft) / chartW;
    const idx = Math.round(ratio * (totalSlots - 1));
    setHoverIndex(idx);
  };

  const isHoverFuture = hoverIndex != null && hoverIndex >= validRows.length && hoverIndex < totalSlots;
  const hoveredMlPoint = isHoverFuture ? mlPoints[hoverIndex - validRows.length] : null;
  const activeHistIdx =
    hoverIndex != null && hoverIndex < validRows.length ? hoverIndex : validRows.length - 1;
  const activePoint = validRows[activeHistIdx];
  const currencySym = market === "US" || market === "NASDAQ" || market === "NYSE" ? "$" : "₹";

  // Sub-chart Y scales
  const SUB_H = 128;
  const subPadTop = 14;
  const subPadBottom = 18;
  const subChartH = SUB_H - subPadTop - subPadBottom;

  const rsiY = (val: number) => subPadTop + subChartH - (Math.max(0, Math.min(100, val)) / 100) * subChartH;

  const macdRange = useMemo(() => {
    if (!indicators) return { min: -1, max: 1 };
    const vals = [
      ...indicators.macd,
      ...indicators.macdSignal,
      ...indicators.macdHist,
    ].filter((v): v is number => v != null && !isNaN(v));
    if (vals.length === 0) return { min: -1, max: 1 };
    const absMax = Math.max(0.01, ...vals.map((v) => Math.abs(v))) * 1.15;
    return { min: -absMax, max: absMax };
  }, [indicators]);

  const macdY = (val: number) =>
    subPadTop + subChartH - ((val - macdRange.min) / (macdRange.max - macdRange.min)) * subChartH;

  const volRange = useMemo(() => {
    if (!indicators) return { min: 0, max: 0.5 };
    const vals = indicators.volatility20.filter((v): v is number => v != null && !isNaN(v));
    if (vals.length === 0) return { min: 0, max: 0.5 };
    const maxV = Math.max(0.05, ...vals) * 1.15;
    return { min: 0, max: maxV };
  }, [indicators]);

  const volY = (val: number) =>
    subPadTop + subChartH - ((val - volRange.min) / (volRange.max - volRange.min)) * subChartH;

  const showRsi = activeOverlays.has("RSI (14)");
  const showMacd = activeOverlays.has("MACD");
  const showVol = activeOverlays.has("Volatility (20D)");

  const activeRsi = indicators?.["RSI (14)"]?.[activeHistIdx] ?? null;
  const activeMacd = indicators?.macd?.[activeHistIdx] ?? null;
  const activeSignal = indicators?.macdSignal?.[activeHistIdx] ?? null;
  const activeHist = indicators?.macdHist?.[activeHistIdx] ?? null;
  const activeVol20 = indicators?.volatility20?.[activeHistIdx] ?? null;

  const xMarkers = showTrajectory
    ? [
        { idx: 0, label: validRows[0]?.date },
        { idx: validRows.length - 1, label: validRows[validRows.length - 1]?.date },
        { idx: totalSlots - 1, label: mlPoints[mlPoints.length - 1]?.date },
      ]
    : [
        { idx: 0, label: validRows[0]?.date },
        { idx: Math.floor(validRows.length / 2), label: validRows[Math.floor(validRows.length / 2)]?.date },
        { idx: validRows.length - 1, label: validRows[validRows.length - 1]?.date },
      ];

  return (
    <div className="interactive-chart-container">
      {/* Chart Top Header: Title, Range Selectors */}
      <div className="chart-header-row">
        <div className="chart-title-group">
          <h3 className="chart-title">Price History &amp; Technical Indicator Charts</h3>
          <span className="chart-count-muted">
            {validRows.length} Trading Sessions{showTrajectory ? ` + ${mlPoints.length}D ML Forecast` : ""}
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

      {/* Main Price, Moving Averages & Future ML Trajectory SVG */}
      <div className="chart-svg-wrapper">
        {loading && <div className="chart-loading-overlay">Loading historical price &amp; indicator dynamics…</div>}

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

            {/* Volume Histogram */}
            {validRows.map((r, i) => {
              const x = getX(i);
              const barH = ((r.volume || 0) / (maxVolume || 1)) * 45;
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

            {/* Area Fill & Main Price Line */}
            <path d={areaPath} fill="url(#chartGradient)" />
            <path
              d={pricePath}
              fill="none"
              stroke="#10b981"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {/* Moving Average Overlays */}
            {indicators &&
              OVERLAY_KEYS.map((ind) => {
                if (!activeOverlays.has(ind)) return null;
                const series = indicators[ind];
                const path = buildLinePath(series, getX, getY);
                if (!path) return null;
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
              })}

            {/* Future ML Trajectory Overlay */}
            {showTrajectory && trajConePath && trajLinePath && (
              <g>
                {/* Forecast region subtle tint */}
                <rect
                  x={getX(validRows.length - 1)}
                  y={padTop}
                  width={getX(totalSlots - 1) - getX(validRows.length - 1)}
                  height={chartH}
                  fill="#38bdf8"
                  opacity="0.04"
                />
                {/* Vertical divider at latest actual session */}
                <line
                  x1={getX(validRows.length - 1)}
                  y1={padTop}
                  x2={getX(validRows.length - 1)}
                  y2={padTop + chartH}
                  stroke="#38bdf8"
                  strokeWidth="1"
                  strokeDasharray="4 3"
                  opacity="0.65"
                />
                <text
                  x={Math.min(getX(validRows.length - 1) + 6, padLeft + chartW - 88)}
                  y={padTop + 12}
                  fill="#38bdf8"
                  fontSize="10"
                  fontWeight="700"
                >
                  ML Forecast →
                </text>
                {/* 1-Sigma Confidence Cone */}
                <path d={trajConePath} fill="#38bdf8" opacity="0.16" />
                {/* Projected Trajectory Line */}
                <path
                  d={trajLinePath}
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth="2.2"
                  strokeDasharray="5 3"
                  strokeLinecap="round"
                />
                {/* Terminal Forecast Point */}
                <circle
                  cx={getX(totalSlots - 1)}
                  cy={getY(mlPoints[mlPoints.length - 1].predicted_close)}
                  r="4"
                  fill="#38bdf8"
                  stroke="#ffffff"
                  strokeWidth="1.5"
                />
              </g>
            )}

            {/* Data Quality Flag Markers */}
            {validRows.map((r, i) =>
              r.flag ? (
                <circle
                  key={`flag-${r.date}`}
                  cx={getX(i)}
                  cy={getY(r.close)}
                  r="3.5"
                  fill="#f43f5e"
                  stroke="#ffffff"
                  strokeWidth="1.2"
                />
              ) : null
            )}

            {/* Hover Crosshair */}
            {hoverIndex != null && hoverIndex < totalSlots && (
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
                {isHoverFuture && hoveredMlPoint ? (
                  <circle
                    cx={getX(hoverIndex)}
                    cy={getY(hoveredMlPoint.predicted_close)}
                    r="4.5"
                    fill="#38bdf8"
                    stroke="#ffffff"
                    strokeWidth="2"
                  />
                ) : validRows[hoverIndex] ? (
                  <circle
                    cx={getX(hoverIndex)}
                    cy={getY(validRows[hoverIndex].close)}
                    r="4.5"
                    fill="#10b981"
                    stroke="#ffffff"
                    strokeWidth="2"
                  />
                ) : null}
              </g>
            )}

            {/* X-axis Date Markers */}
            {xMarkers.map((m, pos) => {
              if (!m.label) return null;
              return (
                <text
                  key={`${m.idx}-${pos}`}
                  x={getX(m.idx)}
                  y={padTop + chartH + 20}
                  textAnchor={pos === 0 ? "start" : pos === xMarkers.length - 1 ? "end" : "middle"}
                  fill={pos === xMarkers.length - 1 && showTrajectory ? "#38bdf8" : "#64748b"}
                  fontSize="11"
                >
                  {m.label}
                </text>
              );
            })}
          </svg>
        ) : (
          <div className="chart-empty-state">
            {error || "No price data available for the selected timeframe."}
          </div>
        )}
        {error && validRows.length > 1 && (
          <div className="chart-error-banner">{error}</div>
        )}

        {/* Floating Data Inspector */}
        {isHoverFuture && hoveredMlPoint ? (
          <div className="chart-hover-hud">
            <span className="hud-date">{hoveredMlPoint.date} (ML Day +{hoveredMlPoint.step})</span>
            <span className="hud-indicator" style={{ color: "#38bdf8" }}>
              Projected: <strong>{currencySym}{hoveredMlPoint.predicted_close.toFixed(2)}</strong>
            </span>
            <span className="hud-volume">
              1σ Band: <strong>{currencySym}{hoveredMlPoint.lower_band.toFixed(2)} – {currencySym}{hoveredMlPoint.upper_band.toFixed(2)}</strong>
            </span>
            {mlTrajectory?.last_actual_close || effectiveTrajectory?.last_actual_close ? (
              <span className="hud-indicator" style={{ color: "#38bdf8" }}>
                Est. Move: {(((hoveredMlPoint.predicted_close / (effectiveTrajectory?.last_actual_close ?? 1)) - 1) * 100 >= 0 ? "+" : "")}
                {(((hoveredMlPoint.predicted_close / (effectiveTrajectory?.last_actual_close ?? 1)) - 1) * 100).toFixed(2)}%
              </span>
            ) : null}
          </div>
        ) : activePoint ? (
          <div className="chart-hover-hud">
            <span className="hud-date">{activePoint.date}</span>
            <span className="hud-price">
              Close: <strong>{currencySym}{activePoint.close.toFixed(2)}</strong>
            </span>
            <span className="hud-volume">
              Vol: <strong>{Intl.NumberFormat(undefined, { notation: "compact" }).format(activePoint.volume || 0)}</strong>
            </span>
            {indicators &&
              OVERLAY_KEYS.map((ind) => {
                if (!activeOverlays.has(ind)) return null;
                const val = indicators[ind][activeHistIdx];
                return (
                  <span key={ind} className="hud-indicator" style={{ color: INDICATOR_CONFIG[ind].color }}>
                    {ind.replace(" ", "")}: {val != null ? val.toFixed(2) : "—"}
                  </span>
                );
              })}
            {showTrajectory && effectiveTrajectory && (
              <span className="hud-indicator" style={{ color: "#38bdf8" }}>
                ML +{effectiveTrajectory.horizon_days}D: {currencySym}{effectiveTrajectory.projected_end_close.toFixed(2)} (
                {effectiveTrajectory.projected_return >= 0 ? "+" : ""}
                {(effectiveTrajectory.projected_return * 100).toFixed(1)}%)
              </span>
            )}
            {showRsi && (
              <span className="hud-indicator" style={{ color: INDICATOR_CONFIG["RSI (14)"].color }}>
                RSI14: {activeRsi != null ? activeRsi.toFixed(1) : "—"}
              </span>
            )}
            {showMacd && (
              <span className="hud-indicator" style={{ color: INDICATOR_CONFIG["MACD"].color }}>
                MACD: {activeMacd != null ? activeMacd.toFixed(2) : "—"}
              </span>
            )}
            {showVol && (
              <span className="hud-indicator" style={{ color: INDICATOR_CONFIG["Volatility (20D)"].color }}>
                Vol20D: {activeVol20 != null ? `${(activeVol20 * 100).toFixed(1)}%` : "—"}
              </span>
            )}
          </div>
        ) : null}
      </div>

      {/* Sub-Chart 1: RSI (14) */}
      {validRows.length > 1 && indicators && showRsi && (
        <div className="subchart-panel">
          <div className="subchart-header">
            <div className="subchart-title-group">
              <span className="subchart-dot" style={{ backgroundColor: INDICATOR_CONFIG["RSI (14)"].color }} />
              <span className="subchart-title">RSI (14) — Momentum Oscillator</span>
            </div>
            <div className="subchart-readout">
              <span>
                Value: <strong>{activeRsi != null ? activeRsi.toFixed(1) : "—"}</strong>
              </span>
              {activeRsi != null && (
                <span
                  className={`subchart-tag ${
                    activeRsi > 70 ? "bearish" : activeRsi < 30 ? "bullish" : "neutral"
                  }`}
                >
                  {activeRsi > 70 ? "Overbought (>70)" : activeRsi < 30 ? "Oversold (<30)" : "Neutral (30–70)"}
                </span>
              )}
            </div>
          </div>
          <svg
            className="subchart-svg"
            viewBox={`0 0 ${W} ${SUB_H}`}
            preserveAspectRatio="none"
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverIndex(null)}
          >
            <rect
              x={padLeft}
              y={rsiY(100)}
              width={chartW}
              height={rsiY(70) - rsiY(100)}
              fill="#f43f5e"
              opacity="0.08"
            />
            <rect
              x={padLeft}
              y={rsiY(30)}
              width={chartW}
              height={rsiY(0) - rsiY(30)}
              fill="#10b981"
              opacity="0.08"
            />
            {[70, 50, 30].map((level) => (
              <g key={level}>
                <line
                  x1={padLeft}
                  y1={rsiY(level)}
                  x2={padLeft + chartW}
                  y2={rsiY(level)}
                  stroke={level === 70 ? "#f43f5e" : level === 30 ? "#10b981" : "var(--border-subtle)"}
                  strokeDasharray="3 3"
                  opacity={level === 50 ? 0.6 : 0.75}
                />
                <text
                  x={padLeft - 10}
                  y={rsiY(level) + 3}
                  textAnchor="end"
                  fill="#64748b"
                  fontSize="10"
                  fontFamily="monospace"
                >
                  {level}
                </text>
              </g>
            ))}
            <path
              d={buildLinePath(indicators["RSI (14)"], getX, rsiY)}
              fill="none"
              stroke={INDICATOR_CONFIG["RSI (14)"].color}
              strokeWidth="1.8"
            />
            {hoverIndex != null && (
              <line
                x1={getX(hoverIndex)}
                y1={subPadTop}
                x2={getX(hoverIndex)}
                y2={subPadTop + subChartH}
                stroke="#94a3b8"
                strokeWidth="1"
                strokeDasharray="2 2"
              />
            )}
          </svg>
        </div>
      )}

      {/* Sub-Chart 2: MACD (12, 26, 9) */}
      {validRows.length > 1 && indicators && showMacd && (
        <div className="subchart-panel">
          <div className="subchart-header">
            <div className="subchart-title-group">
              <span className="subchart-dot" style={{ backgroundColor: INDICATOR_CONFIG["MACD"].color }} />
              <span className="subchart-title">MACD (12, 26, 9) — Trend Convergence / Divergence</span>
            </div>
            <div className="subchart-readout">
              <span style={{ color: "#06b6d4" }}>
                MACD: <strong>{activeMacd != null ? activeMacd.toFixed(2) : "—"}</strong>
              </span>
              <span style={{ color: "#f97316" }}>
                Signal: <strong>{activeSignal != null ? activeSignal.toFixed(2) : "—"}</strong>
              </span>
              <span>
                Hist:{" "}
                <strong className={activeHist != null && activeHist >= 0 ? "val-pos" : "val-neg"}>
                  {activeHist != null ? `${activeHist >= 0 ? "+" : ""}${activeHist.toFixed(2)}` : "—"}
                </strong>
              </span>
            </div>
          </div>
          <svg
            className="subchart-svg"
            viewBox={`0 0 ${W} ${SUB_H}`}
            preserveAspectRatio="none"
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverIndex(null)}
          >
            <line
              x1={padLeft}
              y1={macdY(0)}
              x2={padLeft + chartW}
              y2={macdY(0)}
              stroke="var(--border-card)"
              strokeDasharray="3 3"
            />
            <text
              x={padLeft - 10}
              y={macdY(0) + 3}
              textAnchor="end"
              fill="#64748b"
              fontSize="10"
              fontFamily="monospace"
            >
              0
            </text>
            {indicators.macdHist.map((h, i) => {
              if (h == null || isNaN(h)) return null;
              const zeroY = macdY(0);
              const valY = macdY(h);
              const barH = Math.max(1, Math.abs(valY - zeroY));
              const y = Math.min(zeroY, valY);
              const barW = Math.max(1.5, Math.min(5, chartW / Math.max(1, totalSlots) - 1));
              return (
                <rect
                  key={`hist-${validRows[i].date}`}
                  x={getX(i) - barW / 2}
                  y={y}
                  width={barW}
                  height={barH}
                  fill={h >= 0 ? "#10b981" : "#f43f5e"}
                  opacity="0.55"
                />
              );
            })}
            <path
              d={buildLinePath(indicators.macd, getX, macdY)}
              fill="none"
              stroke="#06b6d4"
              strokeWidth="1.7"
            />
            <path
              d={buildLinePath(indicators.macdSignal, getX, macdY)}
              fill="none"
              stroke="#f97316"
              strokeWidth="1.5"
              strokeDasharray="3 2"
            />
            {hoverIndex != null && (
              <line
                x1={getX(hoverIndex)}
                y1={subPadTop}
                x2={getX(hoverIndex)}
                y2={subPadTop + subChartH}
                stroke="#94a3b8"
                strokeWidth="1"
                strokeDasharray="2 2"
              />
            )}
          </svg>
        </div>
      )}

      {/* Sub-Chart 3: Historical Volatility (20D Annualised %) */}
      {validRows.length > 1 && indicators && showVol && (
        <div className="subchart-panel">
          <div className="subchart-header">
            <div className="subchart-title-group">
              <span className="subchart-dot" style={{ backgroundColor: INDICATOR_CONFIG["Volatility (20D)"].color }} />
              <span className="subchart-title">Historical Volatility (20-Day Rolling Annualised)</span>
            </div>
            <div className="subchart-readout">
              <span>
                20D Ann.: <strong>{activeVol20 != null ? `${(activeVol20 * 100).toFixed(1)}%` : "—"}</strong>
              </span>
            </div>
          </div>
          <svg
            className="subchart-svg"
            viewBox={`0 0 ${W} ${SUB_H}`}
            preserveAspectRatio="none"
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverIndex(null)}
          >
            {[0, 0.5, 1].map((pct) => {
              const v = volRange.max * (1 - pct);
              const y = subPadTop + pct * subChartH;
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
                    y={y + 3}
                    textAnchor="end"
                    fill="#64748b"
                    fontSize="10"
                    fontFamily="monospace"
                  >
                    {(v * 100).toFixed(0)}%
                  </text>
                </g>
              );
            })}
            <path
              d={buildLinePath(indicators.volatility20, getX, volY)}
              fill="none"
              stroke={INDICATOR_CONFIG["Volatility (20D)"].color}
              strokeWidth="1.8"
            />
            {hoverIndex != null && (
              <line
                x1={getX(hoverIndex)}
                y1={subPadTop}
                x2={getX(hoverIndex)}
                y2={subPadTop + subChartH}
                stroke="#94a3b8"
                strokeWidth="1"
                strokeDasharray="2 2"
              />
            )}
          </svg>
        </div>
      )}

      {/* Technical Indicator Overlay & Sub-Chart Toggles Bar */}
      <div className="chart-overlays-bar">
        <span className="overlays-label">Indicators &amp; Charts:</span>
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
                <span className="chip-dot" style={{ backgroundColor: cfg.color }} />
                <span className="chip-name">{cfg.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
