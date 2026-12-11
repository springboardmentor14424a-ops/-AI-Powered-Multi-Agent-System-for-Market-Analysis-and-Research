import React, { useState, useEffect, useMemo, useRef } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api/client";
import { searchMarketCompanies, runStockResearch } from "../api/researchHelper";
import { useResearch } from "../context/ResearchContext";

const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];
const PERIODS = ["1mo", "3mo", "6mo", "1y"];
const PLAYFAIR_HEADING = { fontFamily: '"Playfair Display", Georgia, serif' };

export function resolveExchangeSymbol(rawTicker, market = "NSE") {
  const clean = (rawTicker || "").trim().toUpperCase();
  if (!clean) return "";
  if (clean.includes(".")) return clean;

  const m = (market || "NSE").trim().toUpperCase();
  if (m === "NSE") return `${clean}.NS`;
  if (m === "BSE") return `${clean}.BO`;
  return clean;
}

function pickBestSearchMatch(results, query, market) {
  if (!Array.isArray(results) || results.length === 0) return null;
  const q = (query || "").trim().toUpperCase();
  const m = (market || "NSE").trim().toUpperCase();
  const suffix = m === "NSE" ? ".NS" : m === "BSE" ? ".BO" : "";

  const scored = results.map((item) => {
    const sym = String(item.symbol || item.ticker || "").toUpperCase();
    const exch = String(item.exchange || item.market || "").toUpperCase();
    let score = 0;

    if (suffix && sym === `${q}${suffix}`) score += 100;
    else if (suffix && sym.endsWith(suffix) && sym.startsWith(q)) score += 80;
    else if (sym === q) score += 60;
    else if (sym.startsWith(q)) score += 30;

    if (m === "NSE" && (exch.includes("NSE") || sym.endsWith(".NS"))) score += 40;
    if (m === "BSE" && (exch.includes("BSE") || sym.endsWith(".BO"))) score += 40;
    if ((m === "NASDAQ" || m === "NYSE") && !sym.includes(".")) score += 35;

    if (m === "NSE" && (sym.endsWith(".DU") || sym.endsWith(".DE") || sym.endsWith(".L"))) {
      score -= 50;
    }

    return { item, score };
  });

  scored.sort((a, b) => b.score - a.score);
  return scored[0]?.item || results[0];
}

function buildSmoothCurve(coords = []) {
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

function computeRollingSma(closes, windowSize) {
  return closes.map((_, idx) => {
    if (idx + 1 < windowSize) return null;
    const slice = closes.slice(idx + 1 - windowSize, idx + 1);
    const sum = slice.reduce((acc, v) => acc + v, 0);
    return sum / windowSize;
  });
}

function PriceSmaChart({ series }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const [showSma20, setShowSma20] = useState(true);
  const [showSma50, setShowSma50] = useState(true);

  const points = useMemo(() => {
    const raw = (series || [])
      .map((d) => ({
        date: d.date || d.Date || d.timestamp || "",
        close: Number(d.close ?? d.Close ?? d.adj_close ?? d.Adj_Close),
        sma20Raw: d.sma_20 ?? d.sma20 ?? d.SMA_20 ?? null,
        sma50Raw: d.sma_50 ?? d.sma50 ?? d.SMA_50 ?? null,
      }))
      .filter((d) => Number.isFinite(d.close));

    const closes = raw.map((r) => r.close);
    const calc20 = computeRollingSma(closes, 20);
    const calc50 = computeRollingSma(closes, 50);

    return raw.map((r, i) => {
      const explicit20 = r.sma20Raw != null ? Number(r.sma20Raw) : NaN;
      const explicit50 = r.sma50Raw != null ? Number(r.sma50Raw) : NaN;
      return {
        date: r.date,
        close: r.close,
        sma20: Number.isFinite(explicit20) ? explicit20 : calc20[i],
        sma50: Number.isFinite(explicit50) ? explicit50 : calc50[i],
      };
    });
  }, [series]);

  if (points.length < 2) {
    return (
      <div className="h-72 flex items-center justify-center rounded-xl bg-[#06071A] border border-[#1E224A] text-xs text-[#E0E1EE]/60">
        Run a research task to load historical price series.
      </div>
    );
  }

  const w = 720;
  const h = 290;
  const padL = 48;
  const padR = 20;
  const padT = 22;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const allVals = points.flatMap((p) => {
    const vals = [p.close];
    if (showSma20 && p.sma20 != null) vals.push(p.sma20);
    if (showSma50 && p.sma50 != null) vals.push(p.sma50);
    return vals;
  });
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 1;

  const toX = (i) => padL + (i / (points.length - 1)) * plotW;
  const toY = (v) => padT + plotH - ((v - minVal) / span) * plotH;

  const closePath = buildSmoothCurve(
    points.map((p, i) => ({ x: toX(i), y: toY(p.close) }))
  );

  const sma20Coords = showSma20
    ? points
        .map((p, i) => (p.sma20 != null ? { x: toX(i), y: toY(p.sma20) } : null))
        .filter(Boolean)
    : [];
  const sma20Path = sma20Coords.length > 1 ? buildSmoothCurve(sma20Coords) : "";

  const sma50Coords = showSma50
    ? points
        .map((p, i) => (p.sma50 != null ? { x: toX(i), y: toY(p.sma50) } : null))
        .filter(Boolean)
    : [];
  const sma50Path = sma50Coords.length > 1 ? buildSmoothCurve(sma50Coords) : "";

  const activeIdx =
    hoverIdx != null ? Math.max(0, Math.min(points.length - 1, hoverIdx)) : points.length - 1;
  const activePt = points[activeIdx];

  const handleMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width) return;
    const relX = ((e.clientX - rect.left) / rect.width) * w;
    const clamped = Math.max(padL, Math.min(w - padR, relX));
    const idx = Math.round(((clamped - padL) / Math.max(plotW, 1)) * (points.length - 1));
    setHoverIdx(Math.max(0, Math.min(points.length - 1, idx)));
  };

  return (
    <div className="rounded-xl bg-[#06071A] border border-[#1E224A] p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <span className="text-[#E6C27A] font-mono">
            ● Close: <strong>{activePt.close.toFixed(2)}</strong>
          </span>
          <button
            type="button"
            onClick={() => setShowSma20((prev) => !prev)}
            className={`font-mono transition-opacity ${
              showSma20 ? "text-sky-400 opacity-100" : "text-sky-400/40"
            }`}
          >
            ┄ SMA 20 {activePt.sma20 != null ? `(${activePt.sma20.toFixed(2)})` : ""}
          </button>
          <button
            type="button"
            onClick={() => setShowSma50((prev) => !prev)}
            className={`font-mono transition-opacity ${
              showSma50 ? "text-purple-400 opacity-100" : "text-purple-400/40"
            }`}
          >
            ┄ SMA 50 {activePt.sma50 != null ? `(${activePt.sma50.toFixed(2)})` : ""}
          </button>
        </div>
        <span className="text-[#F5D793] font-mono">{activePt.date}</span>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        onMouseMove={handleMove}
        onMouseLeave={() => setHoverIdx(null)}
        className="w-full h-72 overflow-visible select-none cursor-crosshair"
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

        <path d={closePath} fill="none" stroke="#E6C27A" strokeWidth="2.4" />
        {sma20Path && (
          <path
            d={sma20Path}
            fill="none"
            stroke="#60A5FA"
            strokeWidth="1.7"
            strokeDasharray="4 4"
          />
        )}
        {sma50Path && (
          <path
            d={sma50Path}
            fill="none"
            stroke="#C084FC"
            strokeWidth="1.7"
            strokeDasharray="2 3"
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
          cy={toY(activePt.close)}
          r={5.5}
          fill="#F5D793"
          stroke="#06071A"
          strokeWidth="2"
        />
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#E0E1EE]/60 border-t border-[#1E224A] pt-2.5 font-mono">
        <span>From: {points[0].date || "—"}</span>
        <span>
          Range: {minVal.toFixed(2)} – {maxVal.toFixed(2)} ({points.length} sessions)
        </span>
        <span>To: {points[points.length - 1].date || "—"}</span>
      </div>
    </div>
  );
}

export default function StockResearchPage() {
  const navigate = useNavigate();
  const {
    activeTaskId,
    selectedTicker,
    setSelectedTicker,
    selectedMarket,
    setSelectedMarket,
    selectedPeriod,
    setSelectedPeriod,
    activeReport,
    setActiveReport,
    selectTask,
    loadTasksHistory,
  } = useResearch();

  const [query, setQuery] = useState(selectedTicker || "RELIANCE");
  const [market, setMarket] = useState(selectedMarket || "NSE");
  const [period, setPeriod] = useState(selectedPeriod || "6mo");
  const [suggestions, setSuggestions] = useState([]);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [watchlist, setWatchlist] = useState([]);
  const [auditOpen, setAuditOpen] = useState(false);

  const searchSeqRef = useRef(0);
  const submittingRef = useRef(false);

  useEffect(() => {
    const id = "playfair-display-font";
    if (!document.getElementById(id)) {
      const link = document.createElement("link");
      link.id = id;
      link.rel = "stylesheet";
      link.href =
        "https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&display=swap";
      document.head.appendChild(link);
    }
  }, []);

  useEffect(() => {
    setQuery(selectedTicker);
  }, [selectedTicker]);

  useEffect(() => {
    setMarket(selectedMarket);
  }, [selectedMarket]);

  useEffect(() => {
    setPeriod(selectedPeriod);
  }, [selectedPeriod]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await api.get("/watchlist");
        const list = Array.isArray(res.data)
          ? res.data
          : res.data?.items || res.data?.watchlist || [];
        if (active) setWatchlist(list);
      } catch {
        if (active) {
          setWatchlist([
            { symbol: "RELIANCE", market: "NSE", name: "Reliance Industries" },
            { symbol: "WIPRO", market: "NSE", name: "Wipro Ltd" },
            { symbol: "MSFT", market: "NASDAQ", name: "Microsoft Corp." },
            { symbol: "AAPL", market: "NASDAQ", name: "Apple Inc." },
          ]);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (!dropdownOpen || submittingRef.current || trimmed.length < 1) {
      setSuggestions([]);
      return;
    }

    const seq = ++searchSeqRef.current;
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const raw = await searchMarketCompanies(trimmed, market);
        if (seq !== searchSeqRef.current || !dropdownOpen || submittingRef.current) return;
        const list = Array.isArray(raw) ? raw : raw?.results || [];
        setSuggestions(list.slice(0, 6));
      } catch {
        if (seq === searchSeqRef.current) setSuggestions([]);
      } finally {
        if (seq === searchSeqRef.current) setSearching(false);
      }
    }, 250);

    return () => clearTimeout(timer);
  }, [query, market, dropdownOpen]);

  const reportObj = useMemo(() => {
    if (!activeReport) return null;
    return activeReport.report || activeReport;
  }, [activeReport]);

  const resolvedSymbol = useMemo(() => {
    const best = pickBestSearchMatch(suggestions, query, market);
    if (best?.symbol || best?.ticker) {
      return String(best.symbol || best.ticker).toUpperCase();
    }
    return resolveExchangeSymbol(query, market);
  }, [suggestions, query, market]);

  const handleRunResearch = async (
    overrideTicker = null,
    overrideMarket = null,
    overridePeriod = null
  ) => {
    const targetRaw = (overrideTicker ?? query ?? "").trim().toUpperCase();
    const targetMarket = (overrideMarket ?? market ?? "NSE").toUpperCase();
    const targetPeriod = overridePeriod ?? period ?? "6mo";

    if (!targetRaw) {
      setErrorMsg("Enter a company name or ticker symbol before running research.");
      return;
    }

    searchSeqRef.current += 1;
    submittingRef.current = true;
    setDropdownOpen(false);
    setSuggestions([]);
    setErrorMsg("");
    setRunning(true);

    try {
      const searchHits = await searchMarketCompanies(targetRaw, targetMarket).catch(() => []);
      const hitList = Array.isArray(searchHits) ? searchHits : searchHits?.results || [];
      const bestMatch = pickBestSearchMatch(hitList, targetRaw, targetMarket);

      const finalSymbol =
        bestMatch?.symbol || bestMatch?.ticker
          ? String(bestMatch.symbol || bestMatch.ticker).toUpperCase()
          : resolveExchangeSymbol(targetRaw, targetMarket);

      setSelectedTicker(targetRaw);
      setSelectedMarket(targetMarket);
      setSelectedPeriod(targetPeriod);

      const payload = await runStockResearch({
        ticker: finalSymbol,
        raw_ticker: targetRaw,
        market: targetMarket,
        period: targetPeriod,
      });

      const normalized = payload?.report ? payload : { report: payload };
      setActiveReport(normalized);

      const taskId = payload?.task_id || payload?.id || normalized?.report?.task_id;
      if (taskId) {
        await selectTask(taskId, normalized);
      }
      await loadTasksHistory();
    } catch (err) {
      const detail =
        err?.response?.data?.detail || err?.message || "Failed to execute stock research.";
      setErrorMsg(String(detail));
    } finally {
      submittingRef.current = false;
      setRunning(false);
    }
  };

  const chartSeries = useMemo(() => {
    const candidates = [
      reportObj?.chart_series,
      reportObj?.market_data?.chart_series,
      activeReport?.market_data?.chart_series,
      reportObj?.technical_details?.chart_series,
      reportObj?.ohlcv,
      reportObj?.market_data?.ohlcv,
      activeReport?.market_data?.ohlcv,
    ];
    for (const c of candidates) {
      if (Array.isArray(c) && c.length > 0) return c;
    }
    return [];
  }, [reportObj, activeReport]);

  const ohlcvRows = reportObj?.ohlcv || reportObj?.market_data?.ohlcv || chartSeries;
  const fundDetails = reportObj?.fundamental_details || {};
  const techDetails = reportObj?.technical_details || {};

  const fullCompanySummary = useMemo(() => {
    if (!reportObj) return "";
    return (
      reportObj.company_profile?.description ||
      reportObj.company_profile?.business_summary ||
      reportObj.company_profile?.long_business_summary ||
      reportObj.company_description ||
      reportObj.business_summary ||
      reportObj.cio_synthesis?.summary ||
      ""
    );
  }, [reportObj]);

  const missingCount = Array.isArray(fundDetails.missing_fields)
    ? fundDetails.missing_fields.length
    : 0;
  const duplicateDatesCount = reportObj?.market_data?.duplicate_dates_removed ?? 0;
  const isConsistent =
    missingCount === 0 &&
    duplicateDatesCount === 0 &&
    Array.isArray(ohlcvRows) &&
    ohlcvRows.length > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1
            style={PLAYFAIR_HEADING}
            className="text-2xl md:text-3xl font-semibold text-[#F5D793]"
          >
            Stock Research & Market Data
          </h1>
          <p className="text-sm text-[#E0E1EE]/70 mt-1">
            Exchange-aware ticker lookup, validated OHLCV retrieval, and multi-agent task launch.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="px-3 py-1.5 rounded-xl bg-[#0E1029] border border-[#1E224A] text-[#E6C27A]">
            Resolved: <strong className="font-mono">{resolvedSymbol || "—"}</strong> ({market})
          </span>
          <button
            type="button"
            onClick={() => setAuditOpen((prev) => !prev)}
            className={`px-3 py-1.5 rounded-xl border font-medium transition-colors ${
              isConsistent
                ? "bg-emerald-950/50 border-emerald-500/40 text-emerald-300"
                : "bg-amber-950/50 border-[#E6C27A]/50 text-[#F5D793]"
            }`}
          >
            {isConsistent
              ? "Data Audit: Passed"
              : `Audit: ${missingCount} Missing • ${duplicateDatesCount} Dupes`}
          </button>
        </div>
      </div>

      {auditOpen && (
        <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#E6C27A]/30 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[#F5D793]">
              Market & Fundamental Data Quality Report
            </span>
            <span className="text-[#E0E1EE]/60">
              Source: {reportObj?.market_data?.source || "yfinance"} • Rows: {ohlcvRows?.length || 0}
            </span>
          </div>
          <p className="text-[#E0E1EE]/80">
            Missing / Unreported Fundamental Fields:{" "}
            <span className="text-[#E6C27A]">
              {missingCount > 0 ? fundDetails.missing_fields.join(", ") : "None flagged"}
            </span>
          </p>
          {Array.isArray(fundDetails.warnings) && fundDetails.warnings.length > 0 && (
            <ul className="list-disc pl-5 text-[#E0E1EE]/70 space-y-0.5">
              {fundDetails.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleRunResearch();
        }}
        className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] grid grid-cols-1 md:grid-cols-12 gap-3 items-end relative"
      >
        <div className="md:col-span-5 relative">
          <label className="block text-xs text-[#E0E1EE]/70 mb-1.5">Company Name or Ticker</label>
          <input
            type="text"
            value={query}
            onFocus={() => {
              if (query.trim().length >= 1) setDropdownOpen(true);
            }}
            onChange={(e) => {
              setQuery(e.target.value);
              setDropdownOpen(true);
              if (errorMsg) setErrorMsg("");
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                searchSeqRef.current += 1;
                setDropdownOpen(false);
                setSuggestions([]);
              }
            }}
            placeholder="e.g. RELIANCE, WIPRO, MSFT, AAPL"
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#06071A] border border-[#242958] text-sm text-[#E0E1EE] focus:outline-none focus:border-[#E6C27A]"
          />
          {searching && (
            <span className="absolute right-3 top-9 text-[11px] text-[#E6C27A]">Searching…</span>
          )}

          {dropdownOpen && suggestions.length > 0 && (
            <div className="absolute z-20 left-0 right-0 mt-1 rounded-xl bg-[#121432] border border-[#E6C27A]/30 shadow-xl overflow-hidden">
              {suggestions.map((item, idx) => {
                const sym = item.symbol || item.ticker || "";
                const name = item.name || item.shortname || item.longname || sym;
                const exch = item.exchange || item.market || market;
                return (
                  <button
                    key={`${sym}-${idx}`}
                    type="button"
                    onClick={() => {
                      const baseSym = String(sym).replace(/\.(NS|BO)$/i, "");
                      searchSeqRef.current += 1;
                      submittingRef.current = true;
                      setQuery(baseSym);
                      setDropdownOpen(false);
                      setSuggestions([]);
                      handleRunResearch(baseSym, market, period);
                    }}
                    className="w-full px-3.5 py-2.5 text-left text-xs flex items-center justify-between hover:bg-[#1A1E47] border-b border-[#1E224A]/60 last:border-none"
                  >
                    <div>
                      <span className="font-mono font-semibold text-[#F5D793]">{sym}</span>
                      <span className="ml-2 text-[#E0E1EE]/80">{name}</span>
                    </div>
                    <span className="text-[11px] text-[#E6C27A]/80">{exch}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="md:col-span-3">
          <label className="block text-xs text-[#E0E1EE]/70 mb-1.5">Exchange / Market</label>
          <select
            value={market}
            onChange={(e) => {
              setMarket(e.target.value);
              setDropdownOpen(false);
            }}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#06071A] border border-[#242958] text-sm text-[#E0E1EE] focus:outline-none focus:border-[#E6C27A]"
          >
            {MARKETS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-2">
          <label className="block text-xs text-[#E0E1EE]/70 mb-1.5">Horizon</label>
          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#06071A] border border-[#242958] text-sm text-[#E0E1EE] focus:outline-none focus:border-[#E6C27A]"
          >
            {PERIODS.map((p) => (
              <option key={p} value={p}>
                {p.toUpperCase()}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-2">
          <button
            type="submit"
            disabled={running}
            className="w-full py-2.5 px-4 rounded-xl bg-[#E6C27A] hover:bg-[#F5D793] text-[#06071A] font-semibold text-sm transition-colors disabled:opacity-50"
          >
            {running ? "Analyzing..." : "Run Research"}
          </button>
        </div>
      </form>

      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-500/40 text-rose-200 text-xs">
          {errorMsg}
        </div>
      )}

      {watchlist.length > 0 && (
        <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[#E6C27A] mr-1">Watchlist:</span>
            {watchlist.map((w, i) => {
              const sym = w.symbol || w.ticker;
              const mkt = w.market || "NSE";
              return (
                <button
                  key={`${sym}-${mkt}-${i}`}
                  type="button"
                  onClick={() => {
                    setQuery(sym);
                    setMarket(mkt);
                    handleRunResearch(sym, mkt, period);
                  }}
                  className="px-3 py-1 rounded-lg bg-[#06071A] hover:bg-[#121432] border border-[#242958] text-xs font-mono text-[#E0E1EE] hover:text-[#F5D793] transition-colors"
                >
                  {sym} <span className="text-[#E6C27A]/70">({mkt})</span>
                </button>
              );
            })}
          </div>
          {activeTaskId && (
            <button
              type="button"
              onClick={() => navigate(`/agents/technical?taskId=${encodeURIComponent(activeTaskId)}`)}
              className="text-xs text-[#F5D793] hover:underline"
            >
              Open Technical Forecast →
            </button>
          )}
        </div>
      )}

      {reportObj && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-1 p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-4">
            <div>
              <span className="text-[11px] uppercase tracking-wider text-[#E6C27A]">
                {reportObj.market || market} • {reportObj.analysis_period || period}
              </span>
              <h2
                style={PLAYFAIR_HEADING}
                className="text-xl font-semibold text-[#F5D793] mt-0.5"
              >
                {reportObj.company_name || query}
              </h2>
              <p className="text-xs font-mono text-[#E0E1EE]/60 mt-0.5">
                {reportObj.symbol || resolvedSymbol}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A]">
                <span className="text-[#E0E1EE]/50 block">ML Verdict</span>
                <span className="text-[#F5D793] font-semibold">
                  {fundDetails.ml_verdict || "N/A"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A]">
                <span className="text-[#E0E1EE]/50 block">Trend Signal</span>
                <span className="text-[#E6C27A] font-semibold">
                  {techDetails.trend_signal || "N/A"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A]">
                <span className="text-[#E0E1EE]/50 block">News Sentiment</span>
                <span className="text-[#E0E1EE] font-semibold">
                  {reportObj.news_details?.overall_sentiment || "Neutral"}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A]">
                <span className="text-[#E0E1EE]/50 block">Risk Level</span>
                <span className="text-[#E0E1EE] font-semibold">
                  {reportObj.risk_details?.risk_level || "Moderate"}
                </span>
              </div>
            </div>

            {fullCompanySummary && (
              <div className="border-t border-[#1E224A] pt-3 space-y-1.5">
                <div className="text-[11px] uppercase tracking-wider text-[#E6C27A]">
                  Company Overview
                </div>
                <p className="text-xs leading-relaxed text-[#E0E1EE]/85 whitespace-pre-line break-words">
                  {fullCompanySummary}
                </p>
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                onClick={() =>
                  navigate(`/agents/fundamental${activeTaskId ? `?taskId=${activeTaskId}` : ""}`)
                }
                className="px-3 py-1.5 rounded-lg bg-[#121432] border border-[#E6C27A]/30 text-xs text-[#F5D793]"
              >
                Fundamental View
              </button>
              <button
                type="button"
                onClick={() =>
                  navigate(`/agents/technical${activeTaskId ? `?taskId=${activeTaskId}` : ""}`)
                }
                className="px-3 py-1.5 rounded-lg bg-[#121432] border border-[#E6C27A]/30 text-xs text-[#F5D793]"
              >
                Technical View
              </button>
              <button
                type="button"
                onClick={() =>
                  navigate(`/agents/report${activeTaskId ? `?taskId=${activeTaskId}` : ""}`)
                }
                className="px-3 py-1.5 rounded-lg bg-[#121432] border border-[#E6C27A]/30 text-xs text-[#F5D793]"
              >
                Full Report
              </button>
            </div>
          </div>

          <div className="lg:col-span-2 p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] flex flex-col justify-between space-y-3">
            <div>
              <h3
                style={PLAYFAIR_HEADING}
                className="text-lg font-semibold text-[#F5D793] mb-3"
              >
                Historical Price & Moving Averages
              </h3>
              <PriceSmaChart series={chartSeries} />
            </div>
          </div>
        </div>
      )}

      {Array.isArray(ohlcvRows) && ohlcvRows.length > 0 && (
        <div className="p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A]">
          <h3
            style={PLAYFAIR_HEADING}
            className="text-lg font-semibold text-[#F5D793] mb-3"
          >
            Recent OHLCV Data
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#1E224A] text-[#E6C27A]">
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3">Open</th>
                  <th className="py-2.5 px-3">High</th>
                  <th className="py-2.5 px-3">Low</th>
                  <th className="py-2.5 px-3">Close</th>
                  <th className="py-2.5 px-3">Volume</th>
                </tr>
              </thead>
              <tbody>
                {ohlcvRows
                  .slice(-8)
                  .reverse()
                  .map((row, idx) => (
                    <tr
                      key={idx}
                      className="border-b border-[#1E224A]/50 hover:bg-[#121432]/70 font-mono"
                    >
                      <td className="py-2 px-3">{row.date || row.Date || "—"}</td>
                      <td className="py-2 px-3">{row.open ?? row.Open ?? "—"}</td>
                      <td className="py-2 px-3">{row.high ?? row.High ?? "—"}</td>
                      <td className="py-2 px-3">{row.low ?? row.Low ?? "—"}</td>
                      <td className="py-2 px-3 text-[#F5D793]">{row.close ?? row.Close ?? "—"}</td>
                      <td className="py-2 px-3">{row.volume ?? row.Volume ?? "—"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}