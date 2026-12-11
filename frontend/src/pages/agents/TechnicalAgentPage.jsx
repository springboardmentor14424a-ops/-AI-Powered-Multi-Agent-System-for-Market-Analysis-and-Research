import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useResearch } from "../../context/ResearchContext";

function formatNumber(val, decimals = 2, suffix = "", prefix = "") {
  if (val === null || val === undefined || val === "") return null;
  const num = Number(val);
  if (!Number.isFinite(num)) return null;
  return `${prefix}${num.toFixed(decimals)}${suffix}`;
}

function classifyVolatilityRegime(rawText = "", volNum = null) {
  const s = String(rawText || "").trim().toLowerCase();

  if (s.includes("mix") || s.includes("transit")) {
    return {
      mode: "mixed",
      tag: "Mixed",
      label: "Mixed (Up to 1-Month Horizon)",
      maxDays: 21,
    };
  }
  if (
    s.includes("unstab") ||
    s.includes("volatil") ||
    s.includes("high")
  ) {
    return {
      mode: "unstable",
      tag: "Unstable",
      label: "Unstable (1-Week Horizon)",
      maxDays: 5,
    };
  }
  if (
    s.includes("stab") ||
    s.includes("calm") ||
    s.includes("low")
  ) {
    return {
      mode: "stable",
      tag: "Stable",
      label: "Stable (Up to 1-Month Horizon)",
      maxDays: 21,
    };
  }

  if (volNum != null && Number.isFinite(volNum)) {
    if (volNum >= 35 || volNum >= 3.0) {
      return {
        mode: "unstable",
        tag: "Unstable",
        label: "Unstable (1-Week Horizon)",
        maxDays: 5,
      };
    }
    return {
      mode: "stable",
      tag: "Stable",
      label: "Stable (Up to 1-Month Horizon)",
      maxDays: 21,
    };
  }

  return {
    mode: "mixed",
    tag: "Mixed",
    label: "Mixed (Up to 1-Month Horizon)",
    maxDays: 21,
  };
}

function formatVolatilityWithTag(volNum, tag) {
  const cleanTag = tag || "Mixed";
  if (volNum == null || !Number.isFinite(Number(volNum))) {
    return `Unreported (${cleanTag})`;
  }
  return `${Number(volNum).toFixed(2)}% (${cleanTag})`;
}

function computeRollingSma(closes, windowSize) {
  return closes.map((_, idx) => {
    if (idx + 1 < windowSize) return null;
    const slice = closes.slice(idx + 1 - windowSize, idx + 1);
    return slice.reduce((acc, v) => acc + v, 0) / windowSize;
  });
}

function buildPlainTechnicalNotes({
  signal,
  stabilityMeta,
  volatilityPct,
  effectiveDays,
  rsi,
  sma20,
  sma50,
  sma200,
}) {
  const notes = [];

  if (signal) {
    notes.push(
      `Trend Read: Current momentum signal is "${signal}" under ${stabilityMeta.label}.`
    );
  }
  notes.push(
    `Volatility: ${formatVolatilityWithTag(volatilityPct, stabilityMeta.tag)}.`
  );
  notes.push(
    `Forecast Window: Set to ${effectiveDays} trading day(s) (${
      effectiveDays <= 5 ? "1-week unstable cap" : "up to 1-month window"
    }) so projections stay aligned with regime stability.`
  );
  if (rsi != null) {
    const rsiZone =
      rsi >= 70
        ? "overbought territory (above 70)"
        : rsi <= 30
          ? "oversold territory (below 30)"
          : "neutral/balanced momentum";
    notes.push(`RSI (14) at ${rsi.toFixed(2)}: Indicates ${rsiZone}.`);
  }
  if (sma20 != null && sma50 != null) {
    notes.push(
      `Moving Averages: SMA 20 (${sma20.toFixed(2)}) is ${
        sma20 >= sma50 ? "at or above" : "below"
      } SMA 50 (${sma50.toFixed(2)}), showing ${
        sma20 >= sma50 ? "constructive short-term trend alignment" : "softer short-term momentum"
      }.`
    );
  }
  if (sma200 != null) {
    notes.push(
      `Long-Term Baseline: SMA 200 sits at ${sma200.toFixed(2)} as the broader trend reference.`
    );
  }

  return notes;
}

function IndicatorCard({
  label,
  rawValue,
  displayOverride = null,
  decimals = 2,
  suffix = "",
  prefix = "",
  note = "",
}) {
  const formatted =
    displayOverride !== null
      ? displayOverride
      : formatNumber(rawValue, decimals, suffix, prefix);
  const isMissing = formatted === null || String(formatted).startsWith("Unreported");

  return (
    <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-[#E0E1EE]/70">{label}</span>
        {isMissing && (
          <span className="px-2 py-0.5 rounded-md bg-amber-950/60 border border-[#E6C27A]/40 text-[10px] font-mono text-[#F5D793]">
            N/A
          </span>
        )}
      </div>
      <div
        className={`font-mono text-xl font-semibold ${
          isMissing ? "text-[#E0E1EE]/60" : "text-[#F5D793]"
        }`}
      >
        {formatted ?? "Unreported"}
      </div>
      {note && <p className="text-[11px] leading-snug text-[#E0E1EE]/60">{note}</p>}
    </div>
  );
}

function TechnicalForecastChart({
  series = [],
  forecastPoints = [],
  volatilityPct = null,
  regimeTag = "Mixed",
}) {
  const [hoverIdx, setHoverIdx] = useState(null);

  const hist = useMemo(() => {
    const raw = (Array.isArray(series) ? series : [])
      .map((d, i) => ({
        idx: i,
        date: d.date || d.Date || d.timestamp || `T-${series.length - i}`,
        close: Number(d.close ?? d.Close ?? d.adj_close ?? d.Adj_Close),
        sma20Raw: d.sma_20 ?? d.sma20 ?? d.SMA_20 ?? null,
        sma50Raw: d.sma_50 ?? d.sma50 ?? d.SMA_50 ?? null,
      }))
      .filter((d) => Number.isFinite(d.close));

    const closes = raw.map((r) => r.close);
    const calc20 = computeRollingSma(closes, 20);
    const calc50 = computeRollingSma(closes, 50);

    return raw.map((r, i) => {
      const e20 = r.sma20Raw != null ? Number(r.sma20Raw) : NaN;
      const e50 = r.sma50Raw != null ? Number(r.sma50Raw) : NaN;
      return {
        ...r,
        sma20: Number.isFinite(e20) ? e20 : calc20[i],
        sma50: Number.isFinite(e50) ? e50 : calc50[i],
      };
    });
  }, [series]);

  const fc = useMemo(() => {
    return (Array.isArray(forecastPoints) ? forecastPoints : [])
      .map((f, i) => {
        const val =
          typeof f === "number"
            ? f
            : Number(f?.price ?? f?.forecast ?? f?.close ?? f?.predicted_price ?? NaN);
        const label =
          typeof f === "object" && f !== null ? f.date || `F+${i + 1}` : `F+${i + 1}`;
        return Number.isFinite(val) ? { date: label, value: val } : null;
      })
      .filter(Boolean);
  }, [forecastPoints]);

  if (hist.length < 2) {
    return (
      <div className="h-64 flex items-center justify-center rounded-xl bg-[#06071A] border border-[#1E224A] text-xs text-[#E0E1EE]/60">
        No historical price series available for this task.
      </div>
    );
  }

  const combined = [
    ...hist.map((h) => ({
      date: h.date,
      close: h.close,
      sma20: h.sma20,
      sma50: h.sma50,
      forecast: null,
      isForecast: false,
    })),
    ...fc.map((f) => ({
      date: f.date,
      close: null,
      sma20: null,
      sma50: null,
      forecast: f.value,
      isForecast: true,
    })),
  ];

  const totalCount = combined.length;
  const w = 720;
  const h = 260;
  const padL = 46;
  const padR = 20;
  const padT = 20;
  const padB = 26;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const allVals = [
    ...hist.flatMap((p) =>
      [
        p.close,
        Number.isFinite(p.sma20) ? p.sma20 : null,
        Number.isFinite(p.sma50) ? p.sma50 : null,
      ].filter((v) => v !== null)
    ),
    ...fc.map((p) => p.value),
  ];

  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 1;

  const toX = (i) => padL + (i / Math.max(totalCount - 1, 1)) * plotW;
  const toY = (v) => padT + plotH - ((v - minVal) / span) * plotH;

  const closePath = hist
    .map(
      (p, i) =>
        `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(p.close).toFixed(1)}`
    )
    .join(" ");

  const sma20Pts = hist
    .map((p, i) =>
      Number.isFinite(p.sma20) ? { x: toX(i), y: toY(p.sma20) } : null
    )
    .filter(Boolean);
  const sma20Path = sma20Pts
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");

  const sma50Pts = hist
    .map((p, i) =>
      Number.isFinite(p.sma50) ? { x: toX(i), y: toY(p.sma50) } : null
    )
    .filter(Boolean);
  const sma50Path = sma50Pts
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");

  const lastHist = hist[hist.length - 1];
  const fcCombined =
    fc.length > 0
      ? [
          { x: toX(hist.length - 1), y: toY(lastHist.close) },
          ...fc.map((p, i) => ({ x: toX(hist.length + i), y: toY(p.value) })),
        ]
      : [];
  const fcPath = fcCombined
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");

  const activeIdx =
    hoverIdx != null ? Math.max(0, Math.min(totalCount - 1, hoverIdx)) : hist.length - 1;
  const activePt = combined[activeIdx];
  const activePrice = activePt?.close ?? activePt?.forecast ?? lastHist.close;

  const handleMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width) return;
    const relX = ((e.clientX - rect.left) / rect.width) * w;
    const clamped = Math.max(padL, Math.min(w - padR, relX));
    const idx = Math.round(((clamped - padL) / Math.max(plotW, 1)) * (totalCount - 1));
    setHoverIdx(Math.max(0, Math.min(totalCount - 1, idx)));
  };

  return (
    <div className="rounded-xl bg-[#06071A] border border-[#1E224A] p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
        <div className="flex flex-wrap items-center gap-4">
          <span className="text-[#E6C27A]">
            ● {activePt?.isForecast ? "Forecast" : "Close"} ({activePrice.toFixed(2)})
          </span>
          {Number.isFinite(activePt?.sma20) && (
            <span className="text-sky-400">┄ SMA 20 ({activePt.sma20.toFixed(2)})</span>
          )}
          {Number.isFinite(activePt?.sma50) && (
            <span className="text-purple-400">┄ SMA 50 ({activePt.sma50.toFixed(2)})</span>
          )}
          <span className="text-[#F5D793]">
            Vol: {formatVolatilityWithTag(volatilityPct, regimeTag)}
          </span>
          {fc.length > 0 && (
            <span className="text-emerald-300">
              ┄ {fc.length}d Target ({fc[fc.length - 1].value.toFixed(2)})
            </span>
          )}
        </div>
        <span className="text-[#F5D793]">{activePt?.date}</span>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        onMouseMove={handleMove}
        onMouseLeave={() => setHoverIdx(null)}
        className="w-full h-64 overflow-visible select-none cursor-crosshair"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((frac, idx) => {
          const y = padT + frac * plotH;
          const labelVal = maxVal - frac * span;
          return (
            <g key={idx}>
              <line
                x1={padL}
                x2={w - padR}
                y1={y}
                y2={y}
                stroke="#1E224A"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                className="fill-[#E0E1EE]/50 text-[10px] font-mono"
              >
                {labelVal.toFixed(0)}
              </text>
            </g>
          );
        })}

        <path d={closePath} fill="none" stroke="#E6C27A" strokeWidth="2.2" />
        {sma20Path && (
          <path
            d={sma20Path}
            fill="none"
            stroke="#60A5FA"
            strokeWidth="1.5"
            strokeDasharray="4 4"
          />
        )}
        {sma50Path && (
          <path
            d={sma50Path}
            fill="none"
            stroke="#C084FC"
            strokeWidth="1.5"
            strokeDasharray="2 3"
          />
        )}
        {fcPath && (
          <path
            d={fcPath}
            fill="none"
            stroke="#6EE7B7"
            strokeWidth="2.2"
            strokeDasharray="5 3"
          />
        )}

        <line
          x1={toX(activeIdx)}
          x2={toX(activeIdx)}
          y1={padT}
          y2={padT + plotH}
          stroke="#F5D793"
          strokeOpacity="0.45"
          strokeDasharray="3 3"
        />
        <circle
          cx={toX(activeIdx)}
          cy={toY(activePrice)}
          r={5}
          fill={activePt?.isForecast ? "#6EE7B7" : "#F5D793"}
          stroke="#06071A"
          strokeWidth="2"
        />
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[#E0E1EE]/60 border-t border-[#1E224A] pt-2">
        <span>{hist[0].date}</span>
        <span>
          Range: {minVal.toFixed(2)} – {maxVal.toFixed(2)}
        </span>
        <span>{fc.length > 0 ? fc[fc.length - 1].date : lastHist.date}</span>
      </div>
    </div>
  );
}

export default function TechnicalAgentPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const {
    activeTaskId,
    tasksHistory,
    selectedTicker,
    selectedMarket,
    activeReport,
    selectTask,
    loadTasksHistory,
  } = useResearch();

  const [horizonOverride, setHorizonOverride] = useState("auto");

  useEffect(() => {
    loadTasksHistory?.();
  }, [loadTasksHistory]);

  useEffect(() => {
    const urlTaskId = searchParams.get("taskId");
    if (urlTaskId && urlTaskId !== String(activeTaskId || "")) {
      selectTask?.(urlTaskId);
    }
  }, [searchParams, activeTaskId, selectTask]);

  const reportObj = useMemo(() => {
    if (!activeReport) return null;
    return activeReport.report || activeReport;
  }, [activeReport]);

  const tech = reportObj?.technical_details || reportObj?.technicals || {};
  const risk = reportObj?.risk_details || {};
  const metrics = reportObj?.summary_metrics || reportObj?.market_data?.summary_metrics || {};
  const indicators = tech.indicators || tech;

  const chartSeries = useMemo(() => {
    const candidates = [
      reportObj?.chart_series,
      reportObj?.market_data?.chart_series,
      activeReport?.market_data?.chart_series,
      tech?.chart_series,
      reportObj?.ohlcv,
      reportObj?.market_data?.ohlcv,
      activeReport?.market_data?.ohlcv,
      reportObj?.series,
    ];
    for (const c of candidates) {
      if (Array.isArray(c) && c.length > 0) return c;
    }
    return [];
  }, [reportObj, activeReport, tech]);

  const volatilityPct = useMemo(() => {
    const candidates = [
      tech.volatility?.annualized_percent,
      tech.volatility_pct,
      tech.volatility,
      risk.volatility_annualized_pct,
      risk.volatility_pct,
      risk.volatility,
      metrics.volatility_pct,
    ];
    for (const c of candidates) {
      if (c !== null && c !== undefined && c !== "") {
        const n = Number(c);
        if (Number.isFinite(n)) return n;
      }
    }
    return null;
  }, [tech, risk, metrics]);

  const stabilityMeta = useMemo(() => {
    const rawStability =
      tech.volatility?.stability ||
      tech.stability ||
      tech.regime_stability ||
      tech.market_stability ||
      risk.stability ||
      reportObj?.stability ||
      "";
    return classifyVolatilityRegime(rawStability, volatilityPct);
  }, [tech, risk, reportObj, volatilityPct]);

  const effectiveDays = useMemo(() => {
    const backendForecast = Array.isArray(tech.forecast)
      ? tech.forecast
      : Array.isArray(tech.forecast_series)
        ? tech.forecast_series
        : Array.isArray(tech.forecast?.predicted_prices)
          ? tech.forecast.predicted_prices
          : [];
    const baseLen =
      backendForecast.length > 0 ? backendForecast.length : stabilityMeta.maxDays;

    if (stabilityMeta.mode === "unstable") {
      return Math.min(baseLen, 5);
    }
    if (horizonOverride === "1w") return 5;
    if (horizonOverride === "1m") return 21;
    return Math.min(baseLen, 21);
  }, [tech, stabilityMeta, horizonOverride]);

  const forecastSeries = useMemo(() => {
    const rawFc = Array.isArray(tech.forecast)
      ? tech.forecast
      : Array.isArray(tech.forecast_series)
        ? tech.forecast_series
        : Array.isArray(tech.forecast?.predicted_prices)
          ? tech.forecast.predicted_prices
          : [];

    if (rawFc.length > 0) {
      return rawFc.slice(0, effectiveDays);
    }

    const lastClose = Number(
      chartSeries[chartSeries.length - 1]?.close ??
        chartSeries[chartSeries.length - 1]?.Close ??
        NaN
    );
    const driftPct = Number(
      tech.expected_return_pct ?? tech.projected_move_pct ?? NaN
    );

    if (!Number.isFinite(lastClose) || !Number.isFinite(driftPct)) {
      return [];
    }

    const dailyStep = driftPct / 100 / Math.max(effectiveDays, 1);
    return Array.from({ length: effectiveDays }, (_, i) => ({
      date: `Day +${i + 1}`,
      price: Number((lastClose * (1 + dailyStep * (i + 1))).toFixed(2)),
    }));
  }, [tech, chartSeries, effectiveDays]);

  const rsiNum = useMemo(() => {
    const v = Number(
      indicators.rsi_14 ?? indicators.rsi ?? tech.rsi_14 ?? tech.rsi ?? NaN
    );
    return Number.isFinite(v) ? v : null;
  }, [indicators, tech]);

  const sma20Num = useMemo(() => {
    const v = Number(indicators.sma_20 ?? tech.sma_20 ?? NaN);
    return Number.isFinite(v) ? v : null;
  }, [indicators, tech]);

  const sma50Num = useMemo(() => {
    const v = Number(indicators.sma_50 ?? tech.sma_50 ?? NaN);
    return Number.isFinite(v) ? v : null;
  }, [indicators, tech]);

  const sma200Num = useMemo(() => {
    const v = Number(indicators.sma_200 ?? tech.sma_200 ?? NaN);
    return Number.isFinite(v) ? v : null;
  }, [indicators, tech]);

  const trendSignal = tech.trend_signal || tech.signal || "Neutral / Mixed";
  const rawSummaryText =
    tech.summary ||
    tech.analysis ||
    reportObj?.cio_synthesis?.technical_summary ||
    "";

  const plainNotes = useMemo(
    () =>
      buildPlainTechnicalNotes({
        signal: trendSignal,
        stabilityMeta,
        volatilityPct,
        effectiveDays,
        rsi: rsiNum,
        sma20: sma20Num,
        sma50: sma50Num,
        sma200: sma200Num,
      }),
    [
      trendSignal,
      stabilityMeta,
      volatilityPct,
      effectiveDays,
      rsiNum,
      sma20Num,
      sma50Num,
      sma200Num,
    ]
  );

  const companyName = reportObj?.company_name || selectedTicker || "Target Stock";
  const symbol = reportObj?.symbol || selectedTicker || "—";
  const market = reportObj?.market || selectedMarket || "NSE";
  const warnings = Array.isArray(tech.warnings) ? tech.warnings : [];
  const taskOptions = Array.isArray(tasksHistory) ? tasksHistory : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="text-[11px] uppercase tracking-wider text-[#E6C27A]">
            Agent Workspace • Momentum & Adaptive Forecast
          </span>
          <h1 className="font-display text-2xl md:text-3xl font-semibold text-[#F5D793] mt-0.5">
            Technical Analysis Agent
          </h1>
          <p className="text-sm text-[#E0E1EE]/70 mt-1">
            {companyName} <span className="font-mono text-[#E6C27A]">({symbol})</span> • {market}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {taskOptions.length > 0 && (
            <div className="flex items-center gap-2">
              <label htmlFor="tech-task-select" className="text-xs text-[#E0E1EE]/70">
                Task:
              </label>
              <select
                id="tech-task-select"
                value={activeTaskId || ""}
                onChange={(e) => {
                  const nextId = e.target.value;
                  if (nextId) {
                    selectTask?.(nextId);
                    navigate(`/agents/technical?taskId=${encodeURIComponent(nextId)}`, {
                      replace: true,
                    });
                  }
                }}
                className="px-3 py-1.5 rounded-xl bg-[#0E1029] border border-[#242958] text-xs font-mono text-[#F5D793] focus:outline-none focus:border-[#E6C27A]"
              >
                {taskOptions.map((t, i) => {
                  const id = t.task_id || t.id;
                  const labelSym = t.ticker || t.symbol || "";
                  return (
                    <option key={`${id}-${i}`} value={id}>
                      #{id} {labelSym ? `• ${labelSym}` : ""} {t.status ? `(${t.status})` : ""}
                    </option>
                  );
                })}
              </select>
            </div>
          )}

          <button
            type="button"
            onClick={() => navigate("/research")}
            className="px-3.5 py-1.5 rounded-xl bg-[#121432] hover:bg-[#1A1E47] border border-[#E6C27A]/30 text-xs text-[#F5D793]"
          >
            ← Stock Research
          </button>
        </div>
      </div>

      {!reportObj ? (
        <div className="p-6 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-3">
          <h2 className="font-display text-lg font-semibold text-[#F5D793]">
            No Technical Report Loaded Yet
          </h2>
          <p className="text-xs text-[#E0E1EE]/70">
            Run a research task from Stock Research or pick an existing task from the selector above.
          </p>
          <button
            type="button"
            onClick={() => navigate("/research")}
            className="px-4 py-2 rounded-xl bg-[#E6C27A] text-[#06071A] font-semibold text-xs"
          >
            Go to Stock Research
          </button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1">
              <span className="text-xs text-[#E0E1EE]/60">Trend Signal</span>
              <div className="font-display text-2xl font-semibold text-[#F5D793]">{trendSignal}</div>
              <p className="text-[11px] font-mono text-[#E6C27A]">
                Regime: {stabilityMeta.label} •{" "}
                {formatVolatilityWithTag(volatilityPct, stabilityMeta.tag)}
              </p>
            </div>

            <div className="lg:col-span-2 p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <span className="text-xs font-semibold text-[#F5D793]">
                  Adaptive Forecasting Policy
                </span>
                <p className="text-xs text-[#E0E1EE]/75">
                  Unstable conditions cap the forecast window to{" "}
                  <strong className="text-[#F5D793]">1 week (5d)</strong>; stable/mixed regimes
                  allow up to <strong className="text-[#F5D793]">1 month (21d)</strong>. Active
                  window: <span className="font-mono text-[#E6C27A]">{effectiveDays}d</span>.
                </p>
              </div>

              <div className="flex items-center gap-2 text-xs">
                <span className="text-[#E0E1EE]/65">Window:</span>
                {["auto", "1w", "1m"].map((opt) => {
                  const disabled = stabilityMeta.mode === "unstable" && opt === "1m";
                  const active = horizonOverride === opt;
                  return (
                    <button
                      key={opt}
                      type="button"
                      disabled={disabled}
                      onClick={() => setHorizonOverride(opt)}
                      className={`px-2.5 py-1 rounded-lg border font-mono transition-colors ${
                        active
                          ? "bg-[#E6C27A] text-[#06071A] border-[#E6C27A] font-semibold"
                          : "bg-[#06071A] text-[#E0E1EE]/80 border-[#242958] disabled:opacity-35"
                      }`}
                    >
                      {opt.toUpperCase()}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <IndicatorCard
              label="RSI (14)"
              rawValue={rsiNum}
              decimals={2}
              note="Momentum oscillator (0–100)"
            />
            <IndicatorCard
              label="SMA (20)"
              rawValue={sma20Num}
              decimals={2}
              note="Short-term moving average"
            />
            <IndicatorCard
              label="SMA (50)"
              rawValue={sma50Num}
              decimals={2}
              note="Medium-term moving average"
            />
            <IndicatorCard
              label="SMA (200)"
              rawValue={sma200Num}
              decimals={2}
              note="Long-term trend moving average"
            />
            <IndicatorCard
              label="Volatility (%)"
              rawValue={volatilityPct}
              displayOverride={formatVolatilityWithTag(volatilityPct, stabilityMeta.tag)}
              note="Price fluctuation & regime label"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-3">
              <h2 className="font-display text-lg font-semibold text-[#F5D793]">
                Price Action, Moving Averages & Adaptive Forecast
              </h2>
              <TechnicalForecastChart
                series={chartSeries}
                forecastPoints={forecastSeries}
                volatilityPct={volatilityPct}
                regimeTag={stabilityMeta.tag}
              />
            </div>

            <div className="lg:col-span-1 p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-3">
              <h2 className="font-display text-lg font-semibold text-[#F5D793]">
                Technical Commentary & Notes
              </h2>

              {rawSummaryText && (
                <div className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A] text-xs font-mono text-[#E6C27A]">
                  {rawSummaryText}
                </div>
              )}

              <ul className="space-y-2 text-xs leading-relaxed text-[#E0E1EE]/85">
                {plainNotes.map((line, i) => {
                  const [head, ...rest] = line.split(": ");
                  return (
                    <li
                      key={i}
                      className="p-2.5 rounded-xl bg-[#06071A]/75 border border-[#1E224A]/80"
                    >
                      <span className="font-semibold text-[#F5D793]">{head}:</span>{" "}
                      <span>{rest.join(": ")}</span>
                    </li>
                  );
                })}
              </ul>

              {warnings.length > 0 && (
                <div className="pt-2 border-t border-[#1E224A] space-y-1">
                  <span className="text-[11px] font-semibold text-[#E6C27A]">
                    Notes & Warnings
                  </span>
                  <ul className="list-disc pl-4 text-xs text-[#E0E1EE]/70 space-y-0.5">
                    {warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}