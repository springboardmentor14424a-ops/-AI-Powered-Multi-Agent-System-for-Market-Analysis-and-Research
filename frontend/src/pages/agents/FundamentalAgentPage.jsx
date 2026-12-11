import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useResearch } from "../../context/ResearchContext";

const COMPANY_PALETTE = ["#F5D793", "#38BDF8", "#C084FC", "#34D399", "#FB7185"];

function parseConfidenceFromText(text = "") {
  const match = String(text).match(/(\d+(?:\.\d+)?)\s*%\s*confidence/i);
  if (!match) return null;
  const num = Number(match[1]);
  return Number.isFinite(num) ? num : null;
}

function parseMetricFromText(text = "", patterns = []) {
  for (const re of patterns) {
    const m = String(text).match(re);
    if (m && m[1] != null) {
      const num = Number(String(m[1]).replace(/,/g, ""));
      if (Number.isFinite(num)) return num;
    }
  }
  return null;
}

function formatNumber(val, decimals = 2, suffix = "", prefix = "") {
  if (val === null || val === undefined || val === "") return null;
  const num = Number(val);
  if (!Number.isFinite(num)) return null;
  return `${prefix}${num.toFixed(decimals)}${suffix}`;
}

function buildSmoothPath(coords = []) {
  if (!Array.isArray(coords) || coords.length === 0) return "";
  if (coords.length === 1) return `M${coords[0].x.toFixed(1)},${coords[0].y.toFixed(1)}`;

  let d = `M${coords[0].x.toFixed(1)},${coords[0].y.toFixed(1)}`;
  for (let i = 0; i < coords.length - 1; i++) {
    const p0 = coords[i === 0 ? i : i - 1];
    const p1 = coords[i];
    const p2 = coords[i + 1];
    const p3 = coords[i + 2 < coords.length ? i + 2 : i + 1];

    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;

    d += ` C${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(
      1
    )} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`;
  }
  return d;
}

function buildPlainEnglishNotes({ verdict, confidence, pe, roe, de, revGrowth, profitMargin }) {
  const notes = [];

  if (verdict) {
    notes.push({
      title: "Overall Verdict",
      body: `Rated "${verdict}"${
        confidence != null ? ` with ${confidence.toFixed(0)}% model confidence` : ""
      }.`,
    });
  }
  if (pe != null) {
    notes.push({
      title: `Price-to-Earnings (P/E ${pe.toFixed(2)}x)`,
      body: `Investors pay ${pe.toFixed(
        2
      )} units of share price for every 1 unit of annual earnings—lower than peers often signals better value.`,
    });
  }
  if (roe != null) {
    notes.push({
      title: `Return on Equity (ROE ${roe.toFixed(2)}%)`,
      body: `Measures how efficiently the company turns shareholders' equity into net profit.`,
    });
  }
  if (profitMargin != null) {
    notes.push({
      title: `Net Profit Margin (${profitMargin.toFixed(2)}%)`,
      body: `Percentage of total revenue kept as profit after all operating costs and taxes.`,
    });
  }
  if (revGrowth != null) {
    notes.push({
      title: `Revenue Growth (${revGrowth.toFixed(2)}%)`,
      body: `Rate at which top-line sales are expanding.`,
    });
  }
  if (de != null) {
    notes.push({
      title: `Debt-to-Equity (${de.toFixed(2)}x)`,
      body: `Compares total debt against shareholder equity; lower leverage reduces financial risk.`,
    });
  }

  return notes;
}

function MetricCard({ label, rawValue, decimals = 2, suffix = "", prefix = "", plainNote = "" }) {
  const formatted = formatNumber(rawValue, decimals, suffix, prefix);
  const isMissing = formatted === null;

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
          isMissing ? "text-[#E0E1EE]/40" : "text-[#F5D793]"
        }`}
      >
        {isMissing ? "Unreported" : formatted}
      </div>
      {plainNote && <p className="text-[11px] leading-snug text-[#E0E1EE]/60">{plainNote}</p>}
    </div>
  );
}

function CompanyMultiLineFundamentalGraph({
  targetSymbol = "STOCK",
  targetMetrics = {},
  peers = [],
}) {
  const [activeCompany, setActiveCompany] = useState(null);
  const [hoverAxisIdx, setHoverAxisIdx] = useState(0);

  const axes = useMemo(
    () => [
      { key: "pb", label: "P/B Ratio", unit: "x", max: 15 },
      { key: "pe", label: "P/E Ratio", unit: "x", max: 50 },
      { key: "roe", label: "ROE", unit: "%", max: 35 },
      { key: "revGrowth", label: "Rev Growth", unit: "%", max: 45 },
      { key: "profitMargin", label: "Profit Margin", unit: "%", max: 35 },
      { key: "de", label: "Debt / Equity", unit: "x", max: 3 },
    ],
    []
  );

  const companies = useMemo(() => {
    const list = [
      {
        id: targetSymbol || "TARGET",
        label: targetSymbol || "Target Stock",
        isTarget: true,
        values: {
          pe: Number.isFinite(Number(targetMetrics.pe)) ? Number(targetMetrics.pe) : null,
          roe: Number.isFinite(Number(targetMetrics.roe)) ? Number(targetMetrics.roe) : null,
          revGrowth: Number.isFinite(Number(targetMetrics.revGrowth))
            ? Number(targetMetrics.revGrowth)
            : null,
          profitMargin: Number.isFinite(Number(targetMetrics.profitMargin))
            ? Number(targetMetrics.profitMargin)
            : null,
          de: Number.isFinite(Number(targetMetrics.de)) ? Number(targetMetrics.de) : null,
        },
      },
    ];

    (Array.isArray(peers) ? peers : []).slice(0, 4).forEach((p, idx) => {
      const sym = String(p.symbol || p.ticker || p.name || `Peer ${idx + 1}`).toUpperCase();
      const pe = Number(p.pe_ratio ?? p.pe ?? p.trailingPE ?? NaN);
      const roe = Number(p.roe_percent ?? p.roe ?? p.return_on_equity ?? NaN);
      const revGrowth = Number(
        p.revenue_growth_percent ?? p.revenue_growth ?? p.rev_growth ?? NaN
      );
      const profitMargin = Number(
        p.profit_margin_percent ?? p.profit_margin ?? p.margin ?? NaN
      );
      const de = Number(p.debt_to_equity ?? p.de ?? NaN);

      const hasAny = [pe, roe, revGrowth, profitMargin, de].some(Number.isFinite);
      if (hasAny) {
        list.push({
          id: `${sym}-${idx}`,
          label: sym,
          isTarget: false,
          values: {
            pe: Number.isFinite(pe) ? pe : null,
            roe: Number.isFinite(roe) ? roe : null,
            revGrowth: Number.isFinite(revGrowth) ? revGrowth : null,
            profitMargin: Number.isFinite(profitMargin) ? profitMargin : null,
            de: Number.isFinite(de) ? de : null,
          },
        });
      }
    });

    return list.map((c, idx) => ({
      ...c,
      color: COMPANY_PALETTE[idx % COMPANY_PALETTE.length],
    }));
  }, [targetSymbol, targetMetrics, peers]);

  const focusedCompany =
    companies.find((c) => c.id === activeCompany) || companies[0] || null;
  const safeAxisIdx = Math.min(hoverAxisIdx, axes.length - 1);
  const currentAxis = axes[safeAxisIdx];

  const w = 800;
  const h = 285;
  const padL = 48;
  const padR = 28;
  const padT = 28;
  const padB = 46;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const toX = (i) => padL + (i / Math.max(axes.length - 1, 1)) * plotW;
  const toYScore = (score) => padT + plotH - (Math.max(0, Math.min(100, score)) / 100) * plotH;

  const handleSvgPointerMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width) return;
    const relX = ((e.clientX - rect.left) / rect.width) * w;
    const clampedX = Math.max(padL, Math.min(w - padR, relX));
    const ratio = (clampedX - padL) / Math.max(plotW, 1);
    const nearest = Math.round(ratio * (axes.length - 1));
    setHoverAxisIdx(Math.max(0, Math.min(axes.length - 1, nearest)));
  };

  return (
    <div className="rounded-xl bg-[#06071A] border border-[#1E224A] p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-[#F5D793]">
            Multi-Company Fundamental Curves (Separate Line per Company)
          </p>
          <p className="text-[11px] text-[#E0E1EE]/60">
            Move across the chart or click a company pill to highlight its line smoothly.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {companies.map((c) => {
            const isHighlighted = focusedCompany?.id === c.id;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => setActiveCompany(c.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg border transition-all duration-200 ${
                  isHighlighted
                    ? "bg-[#0E1029] border-[#E6C27A] text-white font-semibold scale-[1.02]"
                    : "bg-[#0E1029]/60 border-[#242958] text-[#E0E1EE]/75 hover:border-[#E6C27A]/50"
                }`}
              >
                <span
                  className="w-2.5 h-2.5 rounded-full"
                  style={{ backgroundColor: c.color }}
                />
                <span className="font-mono">{c.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="px-3.5 py-2.5 rounded-xl bg-[#0E1029] border border-[#E6C27A]/30 flex flex-wrap items-center justify-between gap-3 text-xs transition-all duration-150">
        <div className="font-semibold text-[#F5D793]">{currentAxis.label}:</div>
        <div className="flex flex-wrap items-center gap-4 font-mono">
          {companies.map((c) => {
            const val = c.values[currentAxis.key];
            return (
              <span
                key={c.id}
                className="inline-flex items-center gap-1.5"
                style={{ color: c.color }}
              >
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: c.color }} />
                <strong>{c.label}:</strong>
                <span>{val != null ? `${val.toFixed(2)}${currentAxis.unit}` : "N/A"}</span>
              </span>
            );
          })}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        onMouseMove={handleSvgPointerMove}
        className="w-full h-64 overflow-visible select-none cursor-crosshair"
      >
        {[0, 25, 50, 75, 100].map((tick, idx) => {
          const y = toYScore(tick);
          return (
            <g key={idx}>
              <line
                x1={padL}
                y1={y}
                x2={w - padR}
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
                {tick}
              </text>
            </g>
          );
        })}

        <line
          x1={toX(safeAxisIdx)}
          y1={padT}
          x2={toX(safeAxisIdx)}
          y2={padT + plotH}
          stroke="#E6C27A"
          strokeOpacity="0.45"
          strokeDasharray="4 4"
        />

        {companies.map((c) => {
          const isHighlighted = focusedCompany?.id === c.id;
          const pts = axes
            .map((ax, i) => {
              const rawV = c.values[ax.key];
              if (rawV == null || !Number.isFinite(rawV)) return null;
              const norm = Math.min(100, Math.max(6, (Math.abs(rawV) / ax.max) * 100));
              return {
                x: toX(i),
                y: toYScore(norm),
                rawV,
                unit: ax.unit,
                axisIdx: i,
              };
            })
            .filter(Boolean);

          const smoothD = buildSmoothPath(pts);

          return (
            <g key={c.id} className="transition-opacity duration-200">
              {smoothD && (
                <path
                  d={smoothD}
                  fill="none"
                  stroke={c.color}
                  strokeWidth={isHighlighted ? "3" : "1.8"}
                  strokeOpacity={isHighlighted ? "1" : "0.55"}
                  className="transition-all duration-200"
                />
              )}
              {pts.map((pt) => {
                const isOnHoverAxis = pt.axisIdx === safeAxisIdx;
                return (
                  <g
                    key={`${c.id}-${pt.axisIdx}`}
                    onMouseEnter={() => {
                      setHoverAxisIdx(pt.axisIdx);
                      setActiveCompany(c.id);
                    }}
                    onClick={() => {
                      setHoverAxisIdx(pt.axisIdx);
                      setActiveCompany(c.id);
                    }}
                    className="cursor-pointer"
                  >
                    <circle cx={pt.x} cy={pt.y} r={16} fill="transparent" />
                    <circle
                      cx={pt.x}
                      cy={pt.y}
                      r={isOnHoverAxis || isHighlighted ? 6 : 4}
                      fill={isOnHoverAxis ? "#06071A" : c.color}
                      stroke={c.color}
                      strokeWidth="2.2"
                      className="transition-all duration-150"
                    />
                  </g>
                );
              })}
            </g>
          );
        })}

        {axes.map((ax, i) => {
          const selected = i === safeAxisIdx;
          return (
            <text
              key={ax.key}
              x={toX(i)}
              y={padT + plotH + 22}
              textAnchor="middle"
              onClick={() => setHoverAxisIdx(i)}
              className={`text-[11px] font-mono cursor-pointer ${
                selected ? "fill-[#F5D793] font-semibold" : "fill-[#E0E1EE]/70"
              }`}
            >
              {ax.label}
            </text>
          );
        })}
      </svg>
    </div>
  );
}

export default function FundamentalAgentPage() {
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

  const fund = reportObj?.fundamental_details || reportObj?.fundamentals || {};
  const ratios = fund.ratios || fund.metrics || fund;
  const rawSummaryText =
    fund.summary ||
    fund.analysis ||
    reportObj?.cio_synthesis?.fundamental_summary ||
    "";

  const verdict = fund.ml_verdict || fund.verdict || "Pending / Unrated";

  const confidence = useMemo(() => {
    const direct = Number(fund.ml_confidence ?? fund.confidence ?? NaN);
    if (Number.isFinite(direct)) {
      return direct <= 1 ? direct * 100 : direct;
    }
    return parseConfidenceFromText(rawSummaryText);
  }, [fund, rawSummaryText]);

  const peValue = useMemo(() => {
    const direct = Number(
      ratios.pe_ratio ??
        ratios.trailing_pe ??
        ratios.trailingPE ??
        ratios.pe ??
        reportObj?.company_profile?.trailing_pe ??
        NaN
    );
    if (Number.isFinite(direct)) return direct;
    return parseMetricFromText(rawSummaryText, [/P\/E:\s*(-?\d+(?:\.\d+)?)/i]);
  }, [ratios, rawSummaryText, reportObj]);

  const roeValue = useMemo(() => {
    const direct = Number(ratios.roe ?? ratios.return_on_equity ?? ratios.returnOnEquity ?? NaN);
    if (Number.isFinite(direct)) return direct;
    return parseMetricFromText(rawSummaryText, [/ROE:\s*(-?\d+(?:\.\d+)?)%?/i]);
  }, [ratios, rawSummaryText]);

  const deValue = useMemo(() => {
    const direct = Number(ratios.debt_to_equity ?? ratios.debtToEquity ?? ratios.de ?? NaN);
    if (Number.isFinite(direct)) return direct;
    return parseMetricFromText(rawSummaryText, [
      /D\/E:\s*(-?\d+(?:\.\d+)?)/i,
      /Debt[\/\s-]*Equity:\s*(-?\d+(?:\.\d+)?)/i,
    ]);
  }, [ratios, rawSummaryText]);

  const revGrowthValue = useMemo(() => {
    const direct = Number(ratios.revenue_growth ?? ratios.revenueGrowth ?? NaN);
    if (Number.isFinite(direct)) return direct;
    return parseMetricFromText(rawSummaryText, [/Rev(?:enue)?\s*Growth:\s*(-?\d+(?:\.\d+)?)%?/i]);
  }, [ratios, rawSummaryText]);

  const profitMarginValue = useMemo(() => {
    const direct = Number(ratios.profit_margin ?? ratios.profitMargin ?? NaN);
    if (Number.isFinite(direct)) return direct;
    return parseMetricFromText(rawSummaryText, [/Profit\s*Margin:\s*(-?\d+(?:\.\d+)?)%?/i]);
  }, [ratios, rawSummaryText]);

  const plainNotes = useMemo(
    () =>
      buildPlainEnglishNotes({
        verdict,
        confidence,
        pe: peValue,
        roe: roeValue,
        de: deValue,
        revGrowth: revGrowthValue,
        profitMargin: profitMarginValue,
      }),
    [verdict, confidence, peValue, roeValue, deValue, revGrowthValue, profitMarginValue]
  );

  const missingFields = Array.isArray(fund.missing_fields) ? fund.missing_fields : [];
  const warnings = Array.isArray(fund.warnings) ? fund.warnings : [];
  const peers = Array.isArray(fund.peers)
    ? fund.peers
    : Array.isArray(fund.peer_comparison)
      ? fund.peer_comparison
      : [];

  const companyName = reportObj?.company_name || selectedTicker || "Target Stock";
  const symbol = reportObj?.symbol || selectedTicker || "—";
  const market = reportObj?.market || selectedMarket || "NSE";
  const taskOptions = Array.isArray(tasksHistory) ? tasksHistory : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="text-[11px] uppercase tracking-wider text-[#E6C27A]">
            Agent Workspace • Fundamental & Valuation
          </span>
          <h1 className="font-display text-2xl md:text-3xl font-semibold text-[#F5D793] mt-0.5">
            Fundamental Analysis Agent
          </h1>
          <p className="text-sm text-[#E0E1EE]/70 mt-1">
            {companyName} <span className="font-mono text-[#E6C27A]">({symbol})</span> • {market}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {taskOptions.length > 0 && (
            <div className="flex items-center gap-2">
              <label htmlFor="fund-task-select" className="text-xs text-[#E0E1EE]/70">
                Task:
              </label>
              <select
                id="fund-task-select"
                value={activeTaskId || ""}
                onChange={(e) => {
                  const nextId = e.target.value;
                  if (nextId) {
                    selectTask?.(nextId);
                    navigate(`/agents/fundamental?taskId=${encodeURIComponent(nextId)}`, {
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
            No Fundamental Report Loaded Yet
          </h2>
          <p className="text-xs text-[#E0E1EE]/70">
            Run a research task from Stock Research or select a completed task from the dropdown above.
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
              <span className="text-xs text-[#E0E1EE]/60">ML Fundamental Verdict</span>
              <div className="font-display text-2xl font-semibold text-[#F5D793]">{verdict}</div>
              <p className="text-xs font-mono text-[#E6C27A]">
                Confidence: {confidence != null ? `${confidence.toFixed(0)}%` : "N/A"}
              </p>
            </div>

            <div className="lg:col-span-2 p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-[#F5D793]">
                  Fundamental Data Integrity Audit
                </span>
                <span className="font-mono text-[#E6C27A]">
                  {missingFields.length === 0
                    ? "0 Missing Fields Flagged"
                    : `${missingFields.length} Unreported Field(s)`}
                </span>
              </div>
              <p className="text-xs text-[#E0E1EE]/80">
                Missing / Null Fields:{" "}
                <span className="font-mono text-[#F5D793]">
                  {missingFields.length > 0 ? missingFields.join(", ") : "None"}
                </span>
              </p>
              {warnings.length > 0 && (
                <ul className="list-disc pl-5 text-xs text-[#E0E1EE]/70 space-y-0.5">
                  {warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <MetricCard
              label="P/E Ratio (TTM)"
              rawValue={peValue}
              decimals={2}
              suffix="x"
              plainNote="Price multiple per unit of earnings"
            />
            <MetricCard
              label="Return on Equity (ROE)"
              rawValue={roeValue}
              decimals={2}
              suffix="%"
              plainNote="Profit generated on equity capital"
            />
            <MetricCard
              label="Debt / Equity"
              rawValue={deValue}
              decimals={2}
              suffix="x"
              plainNote="Borrowed debt relative to equity"
            />
          </div>

          <div className="p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-3">
            <h2 className="font-display text-lg font-semibold text-[#F5D793]">
              Interactive Fundamental & Peer Comparison Graph
            </h2>
            <CompanyMultiLineFundamentalGraph
              targetSymbol={symbol}
              targetMetrics={{
                pe: peValue,
                roe: roeValue,
                revGrowth: revGrowthValue,
                profitMargin: profitMarginValue,
                de: deValue,
              }}
              peers={peers}
            />
          </div>

          <div className="p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-4">
            <h2 className="font-display text-lg font-semibold text-[#F5D793]">
              Fundamental Assessment & Plain-English Notes
            </h2>

            {rawSummaryText && (
              <div className="p-3.5 rounded-xl bg-[#06071A] border border-[#1E224A] text-xs font-mono text-[#E6C27A]">
                {rawSummaryText}
              </div>
            )}

            {plainNotes.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm leading-relaxed text-[#E0E1EE]/85">
                {plainNotes.map((item, i) => (
                  <div
                    key={i}
                    className="p-3.5 rounded-xl bg-[#06071A]/75 border border-[#1E224A]"
                  >
                    <div className="font-semibold text-[#F5D793] text-xs mb-1">{item.title}</div>
                    <p className="text-xs text-[#E0E1EE]/80">{item.body}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[#E0E1EE]/70">
                No fundamental notes available for this task yet.
              </p>
            )}
          </div>
        </>
      )}
    </div>
  );
}