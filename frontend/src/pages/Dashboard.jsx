import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api/client";
import {
  BullGrowthIcon,
  CandlestickIcon,
  CompanyBuildingIcon,
  EyeInspectIcon,
  ForecastIcon,
  HistoryLedgerIcon,
  PortfolioIcon,
  PreferencesSliderIcon,
  RiskAlertIcon,
} from "../components/StockIcons";

const PLAYFAIR_STYLE = { fontFamily: '"Playfair Display", Georgia, serif' };

const KNOWN_INDIAN_TICKERS = new Set([
  "RELIANCE",
  "TCS",
  "INFY",
  "WIPRO",
  "HDFCBANK",
  "ICICIBANK",
  "SBIN",
  "BHARTIARTL",
  "ITC",
  "LT",
  "AXISBANK",
  "KOTAKBANK",
  "HCLTECH",
  "ASIANPAINT",
  "MARUTI",
  "SUNPHARMA",
  "TITAN",
  "BAJFINANCE",
  "ULTRACEMCO",
  "ONGC",
  "NTPC",
  "POWERGRID",
  "COALINDIA",
  "TATASTEEL",
  "JSWSTEEL",
  "HINDUNILVR",
  "M&M",
  "TECHM",
  "ADANIENT",
  "ADANIPORTS",
  "TATAMOTORS",
]);

const KNOWN_US_TICKERS = new Set([
  "AAPL",
  "MSFT",
  "GOOGL",
  "GOOG",
  "AMZN",
  "NVDA",
  "META",
  "TSLA",
  "NFLX",
  "AMD",
  "INTC",
  "CRM",
  "ORCL",
  "ADBE",
  "IBM",
  "JPM",
  "BAC",
  "V",
  "MA",
  "DIS",
  "KO",
  "PEP",
  "WMT",
  "COST",
]);

const COMPARISON_COLORS = ["#F5D793", "#38BDF8", "#C084FC", "#34D399"];

function inferMarketForTicker(rawTicker, fallbackMarket = "NSE") {
  const sym = String(rawTicker || "").trim().toUpperCase();
  if (sym.endsWith(".NS")) return "NSE";
  if (sym.endsWith(".BO")) return "BSE";
  if (KNOWN_INDIAN_TICKERS.has(sym)) {
    return fallbackMarket === "BSE" ? "BSE" : "NSE";
  }
  if (KNOWN_US_TICKERS.has(sym)) {
    return fallbackMarket === "NYSE" ? "NYSE" : "NASDAQ";
  }
  return fallbackMarket || "NSE";
}

function safeParseUser() {
  try {
    const raw = localStorage.getItem("user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function normalizeArray(payload, key) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload[key])) return payload[key];
  return [];
}

function formatMarketCap(cap, currency = "") {
  if (cap === null || cap === undefined || Number.isNaN(Number(cap))) return "Unreported";
  const val = Number(cap);
  const prefix = currency ? `${currency} ` : "";
  if (val >= 1e12) return `${prefix}${(val / 1e12).toFixed(2)}T`;
  if (val >= 1e9) return `${prefix}${(val / 1e9).toFixed(2)}B`;
  if (val >= 1e6) return `${prefix}${(val / 1e6).toFixed(2)}M`;
  return `${prefix}${val.toLocaleString()}`;
}

function formatShortDate(isoOrDate) {
  if (!isoOrDate) return "—";
  const d = new Date(isoOrDate);
  if (Number.isNaN(d.getTime())) return String(isoOrDate).slice(0, 10);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const yyyy = d.getFullYear();
  return `${mm}/${dd}/${yyyy}`;
}

function buildPolyline(series, key, minVal, span, width, height, padX, padY) {
  if (!Array.isArray(series) || series.length === 0) return "";
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;
  return series
    .map((pt, idx) => {
      const val = Number(pt?.[key]);
      if (!Number.isFinite(val)) return null;
      const x =
        series.length === 1
          ? padX + plotW / 2
          : padX + (idx / (series.length - 1)) * plotW;
      const y = padY + (1 - (val - minVal) / span) * plotH;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .filter(Boolean)
    .join(" ");
}

function PriceAndSmaChart({ series = [], currency = "" }) {
  if (!Array.isArray(series) || series.length < 2) return null;

  const normalizedSeries = series.map((pt) => ({
    ...pt,
    sma_20: pt.sma_20 ?? pt.sma20,
  }));

  const width = 760;
  const height = 210;
  const padX = 14;
  const padY = 18;

  const allVals = normalizedSeries.flatMap((pt) =>
    [pt.close, pt.sma_20, pt.sma_50].map(Number).filter(Number.isFinite)
  );
  if (allVals.length === 0) return null;

  const rawMin = Math.min(...allVals);
  const rawMax = Math.max(...allVals);
  const pad = (rawMax - rawMin) * 0.08 || 1;
  const minVal = rawMin - pad;
  const maxVal = rawMax + pad;
  const span = maxVal - minVal || 1;

  const closeLine = buildPolyline(
    normalizedSeries,
    "close",
    minVal,
    span,
    width,
    height,
    padX,
    padY
  );
  const sma20Line = buildPolyline(
    normalizedSeries,
    "sma_20",
    minVal,
    span,
    width,
    height,
    padX,
    padY
  );
  const sma50Line = buildPolyline(
    normalizedSeries,
    "sma_50",
    minVal,
    span,
    width,
    height,
    padX,
    padY
  );

  const firstPt = normalizedSeries[0];
  const lastPt = normalizedSeries[normalizedSeries.length - 1];
  const prefix = currency ? `${currency} ` : "";

  return (
    <div className="p-4 rounded-xl bg-[#06071A] border border-[#E6C27A]/15 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold text-[#F5D793]">
          <CandlestickIcon className="w-4 h-4 text-[#E6C27A]" />
          <span>Price & Moving Averages</span>
        </span>
        <div className="flex flex-wrap items-center gap-3 text-[11px] select-none">
          <span className="text-[#F5D793]">
            ● Close Price: {prefix}
            {lastPt.close}
          </span>
          <span className="text-[#C084FC]">
            ● 20-Day Avg (SMA 20): {prefix}
            {lastPt.sma_20 ?? "Unreported"}
          </span>
          <span className="text-[#38BDF8]">
            ● 50-Day Avg (SMA 50): {prefix}
            {lastPt.sma_50 ?? "Unreported"}
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-48 overflow-visible">
        {[0.25, 0.5, 0.75].map((ratio) => {
          const y = padY + ratio * (height - padY * 2);
          return (
            <line
              key={ratio}
              x1={padX}
              x2={width - padX}
              y1={y}
              y2={y}
              stroke="rgba(230,194,122,0.1)"
              strokeDasharray="3 3"
            />
          );
        })}

        {sma50Line && (
          <polyline
            fill="none"
            stroke="#38BDF8"
            strokeWidth="1.5"
            strokeDasharray="4 3"
            points={sma50Line}
          />
        )}
        {sma20Line && (
          <polyline fill="none" stroke="#C084FC" strokeWidth="1.5" points={sma20Line} />
        )}
        {closeLine && (
          <polyline fill="none" stroke="#F5D793" strokeWidth="2.2" points={closeLine} />
        )}
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 border-t border-white/10 pt-2">
        <span>Start: {firstPt.date}</span>
        <span>
          Price Range: {prefix}
          {rawMin.toFixed(2)} – {prefix}
          {rawMax.toFixed(2)}
        </span>
        <span>End: {lastPt.date}</span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-slate-300 bg-[#0E1029]/80 rounded-lg p-2.5 border border-white/5">
        <div>
          <strong className="text-[#F5D793]">Close Price:</strong> Latest trading session closing price.
        </div>
        <div>
          <strong className="text-[#C084FC]">SMA 20:</strong> Average closing price over the last 20 sessions (short-term trend).
        </div>
        <div>
          <strong className="text-[#38BDF8]">SMA 50:</strong> Average closing price over the last 50 sessions (medium-term trend).
        </div>
      </div>
    </div>
  );
}

function InteractiveComparisonLineChart({ results = [] }) {
  const [metricMode, setMetricMode] = useState("return_pct");
  const [selectedSymbol, setSelectedSymbol] = useState(null);

  const seriesList = useMemo(() => {
    return results
      .map((item, idx) => {
        const rawPts = Array.isArray(item.chart_series) ? item.chart_series : [];
        const closes = rawPts
          .map((p) => ({
            date: p.date || p.Date || `P${idx}`,
            close: Number(p.close ?? p.Close),
          }))
          .filter((p) => Number.isFinite(p.close) && p.close > 0);

        if (closes.length < 2) return null;
        const base = closes[0].close;
        const points = closes.map((p, i) => ({
          idx: i,
          date: p.date,
          close: p.close,
          returnPct: ((p.close - base) / base) * 100,
        }));

        return {
          symbol: item.symbol,
          company_name: item.company_name,
          market: item.market,
          color: COMPARISON_COLORS[idx % COMPARISON_COLORS.length],
          points,
          finalReturn: points[points.length - 1].returnPct,
          finalClose: points[points.length - 1].close,
          currency: item.currency || "",
        };
      })
      .filter(Boolean);
  }, [results]);

  if (seriesList.length === 0) return null;

  const activeSym = selectedSymbol || seriesList[0].symbol;
  const activeSeries = seriesList.find((s) => s.symbol === activeSym) || seriesList[0];

  const width = 760;
  const height = 230;
  const padL = 46;
  const padR = 18;
  const padT = 18;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const allVals = seriesList.flatMap((s) =>
    s.points.map((p) => (metricMode === "return_pct" ? p.returnPct : p.close))
  );
  const rawMin = Math.min(...allVals);
  const rawMax = Math.max(...allVals);
  const pad = (rawMax - rawMin) * 0.1 || 1;
  const minVal = rawMin - pad;
  const maxVal = rawMax + pad;
  const span = maxVal - minVal || 1;

  return (
    <div className="p-4 rounded-xl bg-[#06071A] border border-[#E6C27A]/20 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 style={PLAYFAIR_STYLE} className="text-sm font-semibold text-[#F5D793]">
            Interactive Side-by-Side Comparison Line Chart
          </h4>
          <p className="text-[11px] text-slate-400">
            Click a stock pill below to highlight its trajectory and inspect exact performance.
          </p>
        </div>

        <div className="flex items-center gap-1.5 text-[11px]">
          <button
            type="button"
            onClick={() => setMetricMode("return_pct")}
            className={`px-2.5 py-1 rounded-lg border transition ${
              metricMode === "return_pct"
                ? "bg-[#682EC7] text-[#F5D793] border-[#E6C27A]/50 font-semibold"
                : "bg-[#0E1029] text-slate-300 border-white/10"
            }`}
          >
            % Return
          </button>
          <button
            type="button"
            onClick={() => setMetricMode("close")}
            className={`px-2.5 py-1 rounded-lg border transition ${
              metricMode === "close"
                ? "bg-[#682EC7] text-[#F5D793] border-[#E6C27A]/50 font-semibold"
                : "bg-[#0E1029] text-slate-300 border-white/10"
            }`}
          >
            Close Price
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        {seriesList.map((s) => {
          const isSelected = s.symbol === activeSeries.symbol;
          return (
            <button
              key={s.symbol}
              type="button"
              onClick={() => setSelectedSymbol(s.symbol)}
              className={`inline-flex items-center gap-2 px-3 py-1 rounded-lg border transition ${
                isSelected
                  ? "bg-[#0E1029] border-[#E6C27A] text-white font-semibold"
                  : "bg-[#0E1029]/60 border-white/10 text-slate-300 hover:border-white/25"
              }`}
            >
              <span
                className="w-2.5 h-2.5 rounded-full inline-block"
                style={{ backgroundColor: s.color }}
              />
              <span className="font-mono">{s.symbol}</span>
              <span className="text-[11px] text-slate-400">({s.market})</span>
              <span
                className={`text-[11px] font-mono ${
                  s.finalReturn >= 0 ? "text-[#F5D793]" : "text-rose-400"
                }`}
              >
                {s.finalReturn >= 0 ? "+" : ""}
                {s.finalReturn.toFixed(1)}%
              </span>
            </button>
          );
        })}
      </div>

      <div className="px-3 py-2 rounded-lg bg-[#0E1029] border border-white/10 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div>
          <span className="font-semibold text-[#F5D793]">{activeSeries.company_name}</span>{" "}
          <span className="font-mono text-slate-400">
            ({activeSeries.symbol} • {activeSeries.market})
          </span>
        </div>
        <div className="font-mono text-slate-200">
          Latest Close:{" "}
          <strong className="text-[#F5D793]">
            {activeSeries.currency ? `${activeSeries.currency} ` : ""}
            {activeSeries.finalClose.toFixed(2)}
          </strong>{" "}
          • Period Return:{" "}
          <strong className={activeSeries.finalReturn >= 0 ? "text-emerald-300" : "text-rose-300"}>
            {activeSeries.finalReturn >= 0 ? "+" : ""}
            {activeSeries.finalReturn.toFixed(2)}%
          </strong>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-56 overflow-visible">
        {[0, 0.5, 1].map((frac, idx) => {
          const y = padT + frac * plotH;
          const val = maxVal - frac * span;
          return (
            <g key={idx}>
              <line
                x1={padL}
                x2={width - padR}
                y1={y}
                y2={y}
                stroke="rgba(230,194,122,0.12)"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 6}
                y={y + 4}
                textAnchor="end"
                className="fill-slate-400 text-[10px] font-mono"
              >
                {metricMode === "return_pct" ? `${val.toFixed(0)}%` : val.toFixed(0)}
              </text>
            </g>
          );
        })}

        {seriesList.map((s) => {
          const isSelected = s.symbol === activeSeries.symbol;
          const coords = s.points.map((pt, i) => {
            const v = metricMode === "return_pct" ? pt.returnPct : pt.close;
            const x =
              s.points.length === 1
                ? padL + plotW / 2
                : padL + (i / (s.points.length - 1)) * plotW;
            const y = padT + (1 - (v - minVal) / span) * plotH;
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          });

          return (
            <polyline
              key={s.symbol}
              fill="none"
              stroke={s.color}
              strokeWidth={isSelected ? "2.8" : "1.6"}
              strokeOpacity={isSelected ? "1" : "0.55"}
              points={coords.join(" ")}
              className="cursor-pointer transition-all"
              onClick={() => setSelectedSymbol(s.symbol)}
            />
          );
        })}
      </svg>
    </div>
  );
}

function buildReportFromResponse(data) {
  if (data?.report) {
    return {
      ...data.report,
      profile: data.report.profile || data?.market_data?.profile || {},
      summary_metrics:
        data.report.summary_metrics || data?.market_data?.summary_metrics || {},
      chart_series:
        data.report.chart_series || data?.market_data?.chart_series || [],
      fundamental_details: data.report.fundamental_details || null,
      technical_details: data.report.technical_details || null,
    };
  }
  const bundle = data?.market_data;
  const task = data?.task;
  if (!bundle && !task) return null;

  const profile = bundle?.profile || {};
  const metrics = bundle?.summary_metrics || {};
  const validation = bundle?.validation || {};
  const retPct = Number(metrics.period_return_pct ?? 0);
  const conviction =
    retPct > 8
      ? "High Conviction Buy"
      : retPct < -5
        ? "Cautious / Underweight"
        : "Moderate / Hold";

  return {
    company_name: profile.company_name || task?.ticker || bundle?.symbol || "Equity",
    symbol: bundle?.symbol || task?.ticker || "",
    market: bundle?.market || task?.market || "",
    analysis_period: bundle?.analysis_period || task?.analysis_period || "",
    profile,
    summary_metrics: metrics,
    chart_series: bundle?.chart_series || [],
    cio_synthesis: {
      conviction,
      summary: task?.summary || "Market data and validation bundle retrieved.",
    },
    agents: {
      fundamental: `Sector: ${profile.sector || "N/A"} | Industry: ${profile.industry || "N/A"} | Currency: ${profile.currency || "N/A"}`,
      technical: `Latest Close: ${metrics.latest_close ?? "N/A"} | Period Return: ${retPct >= 0 ? "+" : ""}${retPct.toFixed(2)}% (${metrics.rows_count ?? 0} sessions)`,
      risk:
        validation.warnings && validation.warnings.length > 0
          ? validation.warnings.join("; ")
          : "OHLCV integrity checks passed with zero anomalies.",
    },
  };
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [user, setUser] = useState(safeParseUser);

  const [activeTab, setActiveTab] = useState("search");
  const [prefs, setPrefs] = useState({
    preferred_market: "NSE",
    analysis_period: "1 Year",
    risk_tolerance: "Moderate",
  });
  const [stocks, setStocks] = useState([]);
  const [history, setHistory] = useState([]);

  const [newTicker, setNewTicker] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [researchTicker, setResearchTicker] = useState("");
  const [compareTickers, setCompareTickers] = useState("");
  const [comparisonResults, setComparisonResults] = useState([]);
  const [report, setReport] = useState(null);

  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [runningResearch, setRunningResearch] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);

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

  const loadWorkspace = async () => {
    try {
      const [meRes, prefRes, stocksRes, histRes] = await Promise.all([
        api.get("/auth/me").catch(() => null),
        api.get("/workspace/preferences"),
        api.get("/workspace/stocks"),
        api.get("/research/history"),
      ]);

      if (meRes?.data) {
        setUser(meRes.data);
        localStorage.setItem("user", JSON.stringify(meRes.data));
      }

      const prefPayload = prefRes.data?.preferences || prefRes.data;
      if (prefPayload && typeof prefPayload === "object") {
        setPrefs((prev) => ({ ...prev, ...prefPayload }));
      }

      setStocks(normalizeArray(stocksRes.data, "stocks"));
      setHistory(normalizeArray(histRes.data, "tasks"));
    } catch (err) {
      if (err.response?.status === 401) {
        localStorage.removeItem("token");
        localStorage.removeItem("access_token");
        navigate("/login");
      } else {
        setErrorMsg("Could not load workspace data.");
      }
    }
  };

  useEffect(() => {
    const token = localStorage.getItem("token") || localStorage.getItem("access_token");
    if (!token) {
      navigate("/login");
      return;
    }
    loadWorkspace();
  }, []);

  const safeHistory = Array.isArray(history) ? history : [];
  const safeStocks = Array.isArray(stocks) ? stocks : [];

  const stats = useMemo(() => {
    const total = safeHistory.length;
    const completed = safeHistory.filter(
      (t) => String(t.status || "").toLowerCase() === "completed"
    ).length;
    const processing = safeHistory.filter(
      (t) => String(t.status || "").toLowerCase() === "processing"
    ).length;
    const failed = safeHistory.filter(
      (t) => String(t.status || "").toLowerCase() === "failed"
    ).length;
    return { total, completed, processing, failed };
  }, [safeHistory]);

  const firstName = useMemo(() => {
    const raw = user?.full_name || user?.name || user?.email || "Analyst";
    return String(raw).trim().split(/\s+/)[0].replace(/@.*/, "");
  }, [user]);

  const handleSavePreferences = async (e) => {
    if (e) e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");
    setSavingPrefs(true);
    try {
      const res = await api.put("/workspace/preferences", prefs);
      const updated = res.data?.preferences || res.data;
      if (updated && typeof updated === "object") {
        setPrefs((prev) => ({ ...prev, ...updated }));
      }
      setStatusMsg("Preferences saved.");
    } catch {
      setErrorMsg("Failed to save preferences.");
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleAddStock = async (e) => {
    e.preventDefault();
    if (!newTicker.trim()) return;
    setErrorMsg("");
    try {
      const sym = newTicker.trim().toUpperCase();
      const res = await api.post("/workspace/stocks", {
        ticker: sym,
        company_name: newCompany.trim() || sym,
        market: inferMarketForTicker(sym, prefs.preferred_market),
      });
      const added = res.data?.stock || res.data;
      if (added && added.ticker) {
        setStocks((prev) => [
          added,
          ...prev.filter((item) => item.ticker !== added.ticker),
        ]);
      } else {
        const stocksRes = await api.get("/workspace/stocks");
        setStocks(normalizeArray(stocksRes.data, "stocks"));
      }
      setNewTicker("");
      setNewCompany("");
      setStatusMsg("Stock added to watchlist.");
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Could not add stock to watchlist.");
    }
  };

  const handleRemoveStock = async (stockId) => {
    setErrorMsg("");
    try {
      await api.delete(`/workspace/stocks/${stockId}`);
      setStocks((prev) => prev.filter((item) => item.id !== stockId));
    } catch {
      setErrorMsg("Could not remove stock.");
    }
  };

  const handleRunResearch = async (tickerToRun, options = {}) => {
    const target = (tickerToRun || researchTicker).trim().toUpperCase();
    if (!target) return;
    const resolvedMarket =
      options.market || inferMarketForTicker(target, prefs.preferred_market);

    setResearchTicker(target);
    setErrorMsg("");
    setStatusMsg("");
    setRunningResearch(true);

    try {
      const res = await api.post("/research/run", {
        ticker: target,
        market: resolvedMarket,
        analysis_period: options.analysis_period || prefs.analysis_period,
        risk_tolerance: options.risk_tolerance || prefs.risk_tolerance,
      });
      const built = buildReportFromResponse(res.data);
      setReport(built);
      if (options.switchToSearch) {
        setActiveTab("search");
      }
      const histRes = await api.get("/research/history");
      setHistory(normalizeArray(histRes.data, "tasks"));
      setStatusMsg(`Completed research for ${target} (${resolvedMarket}).`);
    } catch (err) {
      setErrorMsg(
        err.response?.data?.detail ||
          err.response?.data?.message ||
          err.message ||
          "Research run failed."
      );
    } finally {
      setRunningResearch(false);
    }
  };

  const handleCompareStocks = async (e) => {
    e.preventDefault();
    const list = compareTickers
      .split(",")
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean)
      .slice(0, 4);

    if (list.length < 2) {
      setErrorMsg(
        "Enter at least 2 comma-separated tickers to compare (e.g. TCS, INFY, MSFT, AAPL)."
      );
      return;
    }

    setErrorMsg("");
    setStatusMsg("");
    setRunningResearch(true);

    try {
      const settled = await Promise.all(
        list.map(async (sym) => {
          const tickerMarket = inferMarketForTicker(sym, prefs.preferred_market);
          const res = await api.post("/research/run", {
            ticker: sym,
            market: tickerMarket,
            analysis_period: prefs.analysis_period,
            risk_tolerance: prefs.risk_tolerance,
          });
          const built = buildReportFromResponse(res.data);
          return {
            symbol: built?.symbol || sym,
            company_name: built?.company_name || sym,
            market: built?.market || tickerMarket,
            latest_close: built?.summary_metrics?.latest_close ?? "Unreported",
            period_return_pct: built?.summary_metrics?.period_return_pct ?? 0,
            volatility_pct:
              built?.technical_details?.volatility?.annualized_percent ??
              built?.summary_metrics?.volatility_pct ??
              0,
            stability: built?.technical_details?.volatility?.stability ?? "Unreported",
            pe_ratio: built?.profile?.pe_ratio,
            currency: built?.profile?.currency || "",
            conviction: built?.cio_synthesis?.conviction || "Unreported",
            chart_series: built?.chart_series || [],
          };
        })
      );
      setComparisonResults(settled);
      const histRes = await api.get("/research/history");
      setHistory(normalizeArray(histRes.data, "tasks"));
      setStatusMsg(`Compared ${settled.map((r) => r.symbol).join(" vs ")}.`);
    } catch (err) {
      setErrorMsg(
        err.response?.data?.detail ||
          err.response?.data?.message ||
          err.message ||
          "Comparison run failed."
      );
    } finally {
      setRunningResearch(false);
    }
  };

  const handleCompareWatchlist = async () => {
    const tickers = safeStocks
      .map((s) => String(s.ticker || "").trim().toUpperCase())
      .filter(Boolean);
    if (tickers.length < 2) {
      setErrorMsg("Save at least 2 stocks in your watchlist to compare.");
      return;
    }
    setCompareTickers(tickers.slice(0, 4).join(", "));
    setActiveTab("compare");
  };

  const handleLogout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    navigate("/login");
  };

  const fullProfileText = useMemo(() => {
    if (!report?.profile) return "";
    return (
      report.profile.summary ||
      report.profile.description ||
      report.profile.long_business_summary ||
      ""
    );
  }, [report]);

  return (
    <div
      style={PLAYFAIR_STYLE}
      className="min-h-screen text-slate-100 px-4 py-6 sm:px-8"
    >
      <div
        className="fixed inset-0 -z-10"
        style={{
          background:
            "radial-gradient(circle at 80% 10%, rgba(104, 46, 199, 0.24), transparent 44%), radial-gradient(circle at 15% 0%, rgba(230, 194, 122, 0.11), transparent 38%), #06071A",
        }}
      />

      <div className="max-w-6xl mx-auto space-y-6">
        {/* Top Navigation Bar */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E6C27A]/15 pb-4">
          <div className="flex items-center gap-3">
            <img
              src="/logo.jpg"
              alt="R-AIstock"
              className="w-10 h-10 rounded-xl object-cover border border-[#E6C27A]/40 shadow-md"
            />
            <div>
              <span
                style={PLAYFAIR_STYLE}
                className="font-semibold tracking-tight text-[#F5D793] text-lg block leading-tight"
              >
                R-AIstock
              </span>
              <span className="text-[11px] text-slate-400">Multi-Agent Equity Research</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="text-xs sm:text-sm text-slate-400">
              {user?.email || "analyst@raistock.local"}
            </span>
            <button
              onClick={handleLogout}
              className="px-3.5 py-1.5 rounded-lg bg-[#0E1029] hover:bg-white/10 border border-[#E6C27A]/20 text-xs sm:text-sm text-slate-200 transition"
            >
              Sign Out
            </button>
          </div>
        </header>

        {/* Welcome Header */}
        <section className="space-y-1">
          <h1 style={PLAYFAIR_STYLE} className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Welcome back, <span className="text-[#F5D793]">{firstName}</span>
          </h1>
          <p className="text-sm text-slate-400">
            Real-time stock search, historical market analysis, and research platform.
          </p>
        </section>

        {/* Feedback Banners */}
        {errorMsg && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-sm">
            {errorMsg}
          </div>
        )}
        {statusMsg && (
          <div className="p-3 rounded-xl bg-[#682EC7]/20 border border-[#E6C27A]/40 text-[#F5D793] text-sm">
            {statusMsg}
          </div>
        )}

        {/* 4 KPI Stat Cards */}
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="flex items-center gap-3.5 bg-[#0E1029] border border-[#E6C27A]/15 rounded-xl p-4">
            <div className="w-10 h-10 rounded-lg bg-[#682EC7]/25 border border-[#8B5CF6]/40 text-[#F5D793] flex items-center justify-center">
              <CandlestickIcon className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xl font-bold text-white leading-tight">{stats.total}</div>
              <div className="text-xs text-slate-400">Total Tasks</div>
            </div>
          </div>

          <div className="flex items-center gap-3.5 bg-[#0E1029] border border-[#E6C27A]/15 rounded-xl p-4">
            <div className="w-10 h-10 rounded-lg bg-[#E6C27A]/15 border border-[#E6C27A]/35 text-[#F5D793] flex items-center justify-center">
              <BullGrowthIcon className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xl font-bold text-[#F5D793] leading-tight">
                {stats.completed}
              </div>
              <div className="text-xs text-slate-400">Completed</div>
            </div>
          </div>

          <div className="flex items-center gap-3.5 bg-[#0E1029] border border-[#E6C27A]/15 rounded-xl p-4">
            <div className="w-10 h-10 rounded-lg bg-[#682EC7]/25 border border-[#8B5CF6]/40 text-[#C084FC] flex items-center justify-center">
              <ForecastIcon className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xl font-bold text-white leading-tight">
                {stats.processing}
              </div>
              <div className="text-xs text-slate-400">Processing</div>
            </div>
          </div>

          <div className="flex items-center gap-3.5 bg-[#0E1029] border border-[#E6C27A]/15 rounded-xl p-4">
            <div className="w-10 h-10 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 flex items-center justify-center">
              <RiskAlertIcon className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xl font-bold text-white leading-tight">{stats.failed}</div>
              <div className="text-xs text-slate-400">Failed</div>
            </div>
          </div>
        </section>

        {/* Pill Tab Bar */}
        <nav className="inline-flex flex-wrap items-center gap-1.5 bg-[#0E1029] border border-[#E6C27A]/15 rounded-xl p-1.5">
          {[
            { id: "search", label: "Stock Search & OHLCV", Icon: CandlestickIcon },
            { id: "history", label: "Research History", Icon: HistoryLedgerIcon },
            { id: "watchlist", label: "Watchlist", Icon: PortfolioIcon },
            { id: "compare", label: "Side-by-Side Comparison", Icon: BullGrowthIcon },
          ].map(({ id, label, Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                onClick={() => setActiveTab(id)}
                className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-medium transition ${
                  active
                    ? "bg-[#682EC7] text-[#F5D793] border border-[#E6C27A]/50 font-semibold shadow-sm"
                    : "text-slate-300 hover:bg-white/5"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        {/* TAB 1: Stock Search & OHLCV (with Preferences inside) */}
        {activeTab === "search" && (
          <section className="bg-[#0E1029] border border-[#E6C27A]/15 rounded-2xl p-5 space-y-6">
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 style={PLAYFAIR_STYLE} className="inline-flex items-center gap-2 text-lg font-semibold text-[#F5D793]">
                  <CandlestickIcon className="w-4 h-4 text-[#E6C27A]" />
                  <span>Stock Search & Multi-Agent Analysis</span>
                </h2>
                <span className="text-xs text-slate-400">
                  Market:{" "}
                  <strong className="text-[#E6C27A]">{prefs.preferred_market}</strong> • Period:{" "}
                  <strong className="text-slate-200">{prefs.analysis_period}</strong> • Risk:{" "}
                  <strong className="text-slate-200">{prefs.risk_tolerance}</strong>
                </span>
              </div>

              {/* Preferences Controls Inside Stock Search Card */}
              <div className="p-4 rounded-xl bg-[#06071A] border border-[#E6C27A]/15 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#F5D793]">
                    <PreferencesSliderIcon className="w-3.5 h-3.5 text-[#E6C27A]" />
                    <span>Analysis Preferences</span>
                  </span>
                  <button
                    type="button"
                    onClick={handleSavePreferences}
                    disabled={savingPrefs}
                    className="px-3 py-1 rounded-lg bg-[#682EC7]/35 hover:bg-[#682EC7]/55 border border-[#E6C27A]/35 text-[#F5D793] text-xs font-medium disabled:opacity-60 transition"
                  >
                    {savingPrefs ? "Saving..." : "Save Preferences"}
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">Market</label>
                    <select
                      value={prefs.preferred_market}
                      onChange={(e) =>
                        setPrefs({ ...prefs, preferred_market: e.target.value })
                      }
                      className="w-full px-3 py-2 rounded-lg bg-[#0E1029] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-xs sm:text-sm text-white"
                    >
                      <option value="NSE">NSE</option>
                      <option value="BSE">BSE</option>
                      <option value="NASDAQ">NASDAQ</option>
                      <option value="NYSE">NYSE</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">Analysis Period</label>
                    <select
                      value={prefs.analysis_period}
                      onChange={(e) =>
                        setPrefs({ ...prefs, analysis_period: e.target.value })
                      }
                      className="w-full px-3 py-2 rounded-lg bg-[#0E1029] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-xs sm:text-sm text-white"
                    >
                      <option value="1 Month">1 Month</option>
                      <option value="3 Months">3 Months</option>
                      <option value="6 Months">6 Months</option>
                      <option value="1 Year">1 Year</option>
                      <option value="5 Years">5 Years</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] text-slate-400 mb-1">Risk Tolerance</label>
                    <select
                      value={prefs.risk_tolerance}
                      onChange={(e) =>
                        setPrefs({ ...prefs, risk_tolerance: e.target.value })
                      }
                      className="w-full px-3 py-2 rounded-lg bg-[#0E1029] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-xs sm:text-sm text-white"
                    >
                      <option value="Conservative">Conservative</option>
                      <option value="Moderate">Moderate</option>
                      <option value="Aggressive">Aggressive</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row gap-2.5">
                <input
                  type="text"
                  value={researchTicker}
                  onChange={(e) => setResearchTicker(e.target.value)}
                  placeholder="Enter ticker (e.g. TCS, RELIANCE, AAPL, INFY)"
                  className="flex-1 px-3.5 py-2.5 rounded-lg bg-[#06071A] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-sm uppercase text-white placeholder:normal-case"
                />
                <button
                  onClick={() => handleRunResearch()}
                  disabled={runningResearch}
                  className="px-5 py-2.5 rounded-lg bg-[#682EC7] hover:bg-[#5823ad] text-[#F5D793] border border-[#E6C27A]/40 text-sm font-semibold disabled:opacity-60 transition"
                >
                  {runningResearch ? "Analyzing..." : "Run Research"}
                </button>
              </div>
            </div>

            {report && (
              <div className="bg-[#06071A] border border-[#E6C27A]/15 rounded-xl p-4 sm:p-5 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 style={PLAYFAIR_STYLE} className="text-xl font-bold text-white">
                      {report.company_name}{" "}
                      <span className="text-[#E6C27A] text-sm font-mono">({report.symbol})</span>
                    </h3>
                    <p className="text-xs text-slate-400">
                      {report.market} • {report.analysis_period}
                    </p>
                  </div>
                  <span className="px-3 py-1 rounded-full text-xs font-semibold bg-[#E6C27A]/15 text-[#F5D793] border border-[#E6C27A]/40">
                    {report.cio_synthesis?.conviction}
                  </span>
                </div>

                {report.profile && (
                  <div className="p-4 rounded-xl bg-[#0E1029] border border-[#E6C27A]/15 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#E6C27A]">
                        <CompanyBuildingIcon className="w-4 h-4" />
                        <span>Company Profile</span>
                      </span>
                      <span className="text-slate-400 font-mono">
                        {report.profile.exchange || report.market} • {report.profile.currency || "Unreported"}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div>
                        <span className="text-slate-400 block">Sector</span>
                        <span className="text-slate-100 font-medium">
                          {report.profile.sector || "Unreported"}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Industry</span>
                        <span className="text-slate-100 font-medium">
                          {report.profile.industry || "Unreported"}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Market Cap</span>
                        <span className="text-slate-100 font-medium">
                          {formatMarketCap(report.profile.market_cap, report.profile.currency)}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Trailing P/E</span>
                        <span className="text-slate-100 font-medium">
                          {report.profile.pe_ratio != null && Number.isFinite(Number(report.profile.pe_ratio))
                            ? Number(report.profile.pe_ratio).toFixed(2)
                            : "Unreported"}
                        </span>
                      </div>
                    </div>

                    {fullProfileText && (
                      <div className="pt-2.5 border-t border-white/10 space-y-1">
                        <span className="text-[11px] uppercase tracking-wider text-[#E6C27A]/80 block">
                          Business Overview
                        </span>
                        <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-line break-words">
                          {fullProfileText}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                <PriceAndSmaChart
                  series={report.chart_series}
                  currency={report.profile?.currency}
                />

                {/* Clean Summary & Agent Breakdown */}
                <div className="p-4 rounded-xl bg-[#0E1029] border border-[#E6C27A]/15 space-y-3">
                  <div className="text-xs font-semibold text-[#F5D793] uppercase tracking-wider">
                    Key Highlights & Agent Takeaways
                  </div>

                  {report.cio_synthesis?.summary && (
                    <p className="text-xs sm:text-sm text-slate-200 leading-relaxed whitespace-pre-line">
                      {report.cio_synthesis.summary}
                    </p>
                  )}

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs text-slate-300 pt-1">
                    <div className="p-3 rounded-xl bg-[#06071A] border border-white/10 space-y-1">
                      <div className="inline-flex items-center gap-1.5 font-semibold text-[#E6C27A]">
                        <BullGrowthIcon className="w-3.5 h-3.5" />
                        <span>Fundamental Takeaway</span>
                      </div>
                      <div className="text-slate-300 leading-relaxed">
                        {report.agents?.fundamental || "Unreported"}
                      </div>
                    </div>

                    <div className="p-3 rounded-xl bg-[#06071A] border border-white/10 space-y-1">
                      <div className="inline-flex items-center gap-1.5 font-semibold text-[#E6C27A]">
                        <CandlestickIcon className="w-3.5 h-3.5" />
                        <span>Technical Takeaway</span>
                      </div>
                      <div className="text-slate-300 leading-relaxed">
                        {report.agents?.technical || "Unreported"}
                      </div>
                    </div>

                    <div className="p-3 rounded-xl bg-[#06071A] border border-white/10 space-y-1">
                      <div className="inline-flex items-center gap-1.5 font-semibold text-[#E6C27A]">
                        <RiskAlertIcon className="w-3.5 h-3.5" />
                        <span>Risk Takeaway</span>
                      </div>
                      <div className="text-slate-300 leading-relaxed">
                        {report.agents?.risk || "Unreported"}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Fundamental Ratios & Peer Comparison */}
                {report.fundamental_details && (
                  <div className="p-4 rounded-xl bg-[#0E1029] border border-[#E6C27A]/15 space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#F5D793]">
                        <BullGrowthIcon className="w-4 h-4 text-[#E6C27A]" />
                        <span>Fundamental Ratios & Peer Comparison</span>
                      </span>
                      {report.fundamental_details.ml_verdict && (
                        <span className="px-2.5 py-0.5 rounded-full bg-[#682EC7]/30 text-[#F5D793] border border-[#E6C27A]/30">
                          {report.fundamental_details.ml_verdict}{" "}
                          {report.fundamental_details.confidence_score != null
                            ? `(${report.fundamental_details.confidence_score}%)`
                            : ""}
                        </span>
                      )}
                    </div>

                    {report.fundamental_details.status === "error" ? (
                      <div className="space-y-3">
                        <p className="text-amber-300/90">
                          {report.fundamental_details.message ||
                            "Detailed fundamental ratios are unreported for this ticker; showing available profile metrics."}
                        </p>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Trailing P/E</span>
                            <span className="text-white font-semibold">
                              {report.profile?.pe_ratio != null && Number.isFinite(Number(report.profile.pe_ratio))
                                ? Number(report.profile.pe_ratio).toFixed(2)
                                : "Unreported"}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Market Cap</span>
                            <span className="text-white font-semibold">
                              {formatMarketCap(
                                report.profile?.market_cap,
                                report.profile?.currency
                              )}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Sector</span>
                            <span className="text-white font-semibold">
                              {report.profile?.sector || "Unreported"}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Industry</span>
                            <span className="text-white font-semibold">
                              {report.profile?.industry || "Unreported"}
                            </span>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Revenue / Earnings Growth</span>
                            <span className="text-white font-semibold">
                              {report.fundamental_details.ratios_and_metrics
                                ?.revenue_growth_percent ?? "Unreported"}
                              % /{" "}
                              {report.fundamental_details.ratios_and_metrics
                                ?.earnings_growth_percent ?? "Unreported"}
                              %
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Profit Margin</span>
                            <span className="text-white font-semibold">
                              {report.fundamental_details.ratios_and_metrics
                                ?.profit_margin_percent ?? "Unreported"}
                              %
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">Debt / Equity</span>
                            <span className="text-white font-semibold">
                              {report.fundamental_details.ratios_and_metrics?.debt_to_equity ??
                                "Unreported"}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                            <span className="text-slate-400 block">ROE / P/B</span>
                            <span className="text-white font-semibold">
                              {report.fundamental_details.ratios_and_metrics?.roe_percent ?? "Unreported"}%
                              /{" "}
                              {report.fundamental_details.ratios_and_metrics?.pb_ratio ?? "Unreported"}
                            </span>
                          </div>
                        </div>

                        {Array.isArray(report.fundamental_details.peer_comparison) &&
                          report.fundamental_details.peer_comparison.length > 0 && (
                            <div className="overflow-x-auto pt-2 border-t border-white/10">
                              <div className="text-[11px] font-semibold text-slate-400 mb-1.5">
                                Sector Peer Comparison
                              </div>
                              <table className="w-full text-left text-[11px]">
                                <thead className="text-slate-400 uppercase border-b border-white/10">
                                  <tr>
                                    <th className="py-1.5 pr-3">Peer Ticker</th>
                                    <th className="py-1.5 pr-3">P/E Ratio</th>
                                    <th className="py-1.5 pr-3">ROE (%)</th>
                                    <th className="py-1.5">Profit Margin (%)</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-white/5 text-slate-200">
                                  {report.fundamental_details.peer_comparison.map((peer) => (
                                    <tr key={peer.ticker}>
                                      <td className="py-1.5 pr-3 font-mono text-[#E6C27A]">
                                        {peer.ticker}
                                      </td>
                                      <td className="py-1.5 pr-3">{peer.pe_ratio}</td>
                                      <td className="py-1.5 pr-3">{peer.roe_percent}%</td>
                                      <td className="py-1.5">{peer.profit_margin_percent}%</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                      </>
                    )}
                  </div>
                )}

                {/* Technical Indicators & Volatility Forecast */}
                {report.technical_details && report.technical_details.status === "success" && (
                  <div className="p-4 rounded-xl bg-[#0E1029] border border-[#E6C27A]/15 space-y-2.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#F5D793]">
                        <ForecastIcon className="w-4 h-4 text-[#E6C27A]" />
                        <span>Technical Indicators & Volatility Forecast</span>
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full bg-[#E6C27A]/15 text-[#F5D793] border border-[#E6C27A]/35 uppercase text-[11px]">
                        Stability: {report.technical_details.volatility?.stability} (
                        {report.technical_details.volatility?.annualized_percent}%)
                      </span>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                        <span className="text-slate-400 block">EMA (20)</span>
                        <span className="text-white font-semibold">
                          {report.technical_details.indicators?.ema_20 ?? "Unreported"}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                        <span className="text-slate-400 block">RSI (14)</span>
                        <span className="text-white font-semibold">
                          {report.technical_details.indicators?.rsi_14 ?? "Unreported"}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                        <span className="text-slate-400 block">MACD / Signal</span>
                        <span className="text-white font-semibold">
                          {report.technical_details.indicators?.macd ?? "Unreported"} /{" "}
                          {report.technical_details.indicators?.signal_line ?? "Unreported"}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#06071A] border border-white/10">
                        <span className="text-slate-400 block">
                          {report.technical_details.forecast?.horizon_days}-Day Forecast Target
                        </span>
                        <span className="text-[#F5D793] font-semibold">
                          {report.technical_details.forecast?.predicted_prices?.slice(-1)[0] ??
                            "Unreported"}
                        </span>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        {/* TAB 2: Research History */}
        {activeTab === "history" && (
          <section className="bg-[#0E1029] border border-[#E6C27A]/15 rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 style={PLAYFAIR_STYLE} className="inline-flex items-center gap-2 text-lg font-semibold text-[#F5D793]">
                <HistoryLedgerIcon className="w-4 h-4 text-[#E6C27A]" />
                <span>Research History</span>
              </h2>
              <button
                onClick={() => setActiveTab("search")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#682EC7] hover:bg-[#5823ad] text-[#F5D793] border border-[#E6C27A]/40 text-xs sm:text-sm font-semibold transition"
              >
                <span>+</span>
                <span>New Research</span>
              </button>
            </div>

            <div className="overflow-x-auto rounded-xl border border-[#E6C27A]/15 bg-[#06071A]">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#E6C27A]/15 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <th className="py-3.5 px-4">Company</th>
                    <th className="py-3.5 px-4">Ticker</th>
                    <th className="py-3.5 px-4">Market</th>
                    <th className="py-3.5 px-4">Period</th>
                    <th className="py-3.5 px-4">Date</th>
                    <th className="py-3.5 px-4">Status</th>
                    <th className="py-3.5 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-sm">
                  {safeHistory.map((task) => {
                    const statusLower = String(task.status || "").toLowerCase();
                    const isProcessing = statusLower === "processing";
                    const isFailed = statusLower === "failed";
                    const matchedWatch = safeStocks.find(
                      (s) =>
                        String(s.ticker || "").toUpperCase() ===
                        String(task.ticker || "").toUpperCase()
                    );
                    const companyLabel = matchedWatch?.company_name || task.ticker;

                    return (
                      <tr key={task.id} className="hover:bg-white/[0.02] transition">
                        <td className="py-3.5 px-4 font-medium text-white">{companyLabel}</td>
                        <td className="py-3.5 px-4 font-mono text-[#E6C27A]">{task.ticker}</td>
                        <td className="py-3.5 px-4 text-slate-300">{task.market}</td>
                        <td className="py-3.5 px-4 text-slate-300">{task.analysis_period}</td>
                        <td className="py-3.5 px-4 text-slate-400">
                          {formatShortDate(task.created_at)}
                        </td>
                        <td className="py-3.5 px-4">
                          <span
                            className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                              isProcessing
                                ? "bg-[#682EC7]/25 text-[#C084FC] border-[#8B5CF6]/40"
                                : isFailed
                                  ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                                  : "bg-[#E6C27A]/15 text-[#F5D793] border-[#E6C27A]/35"
                            }`}
                          >
                            {task.status || "Completed"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-right">
                          {isProcessing ? (
                            <span className="inline-flex items-center gap-1.5 text-xs text-slate-400">
                              <ForecastIcon className="w-3.5 h-3.5" />
                              <span>Processing...</span>
                            </span>
                          ) : (
                            <button
                              onClick={() =>
                                handleRunResearch(task.ticker, {
                                  market: task.market,
                                  analysis_period: task.analysis_period,
                                  switchToSearch: true,
                                })
                              }
                              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-200 hover:text-[#F5D793] transition"
                            >
                              <EyeInspectIcon className="w-3.5 h-3.5" />
                              <span>View Report</span>
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}

                  {safeHistory.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-8 px-4 text-center text-sm text-slate-400">
                        No research runs yet. Click <strong>+ New Research</strong> to analyze a stock.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* TAB 3: Watchlist */}
        {activeTab === "watchlist" && (
          <section className="bg-[#0E1029] border border-[#E6C27A]/15 rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 style={PLAYFAIR_STYLE} className="inline-flex items-center gap-2 text-lg font-semibold text-[#F5D793]">
                <PortfolioIcon className="w-4 h-4 text-[#E6C27A]" />
                <span>Watchlist</span>
              </h2>
              {safeStocks.length >= 2 && (
                <button
                  onClick={handleCompareWatchlist}
                  className="px-3.5 py-1.5 rounded-lg bg-[#682EC7]/35 hover:bg-[#682EC7]/55 border border-[#E6C27A]/35 text-[#F5D793] text-xs font-semibold transition"
                >
                  Load in Side-by-Side Comparison
                </button>
              )}
            </div>

            <form onSubmit={handleAddStock} className="flex flex-wrap gap-2.5">
              <input
                type="text"
                value={newTicker}
                onChange={(e) => setNewTicker(e.target.value)}
                placeholder="Ticker (e.g. INFY)"
                className="w-36 px-3 py-2 rounded-lg bg-[#06071A] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-sm uppercase text-white placeholder:normal-case"
              />
              <input
                type="text"
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                placeholder="Company name (optional)"
                className="flex-1 min-w-[160px] px-3 py-2 rounded-lg bg-[#06071A] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-sm text-white"
              />
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-[#682EC7] hover:bg-[#5823ad] text-[#F5D793] border border-[#E6C27A]/40 text-sm font-semibold"
              >
                Add Stock
              </button>
            </form>

            <ul className="space-y-2">
              {safeStocks.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 bg-[#06071A] px-4 py-3 rounded-xl border border-white/10"
                >
                  <div>
                    <span className="font-mono font-semibold text-sm text-[#E6C27A]">
                      {item.ticker}
                    </span>
                    <span className="text-sm text-slate-300 ml-2.5">{item.company_name}</span>
                    <span className="text-xs text-slate-400 ml-2">• {item.market}</span>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() =>
                        handleRunResearch(item.ticker, {
                          market: item.market,
                          switchToSearch: true,
                        })
                      }
                      className="text-xs px-3 py-1.5 rounded-lg bg-[#682EC7]/30 text-[#F5D793] hover:bg-[#682EC7]/50 border border-[#E6C27A]/25 font-medium"
                    >
                      Research
                    </button>
                    <button
                      onClick={() => handleRemoveStock(item.id)}
                      className="text-xs px-3 py-1.5 rounded-lg bg-rose-500/15 text-rose-300 hover:bg-rose-500/25"
                    >
                      Remove
                    </button>
                  </div>
                </li>
              ))}
              {safeStocks.length === 0 && (
                <p className="text-xs text-slate-400">No stocks saved in your watchlist yet.</p>
              )}
            </ul>
          </section>
        )}

        {/* TAB 4: Side-by-Side Stock Comparison (in place of Preferences) */}
        {activeTab === "compare" && (
          <section className="bg-[#0E1029] border border-[#E6C27A]/15 rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 style={PLAYFAIR_STYLE} className="inline-flex items-center gap-2 text-lg font-semibold text-[#F5D793]">
                <BullGrowthIcon className="w-4 h-4 text-[#E6C27A]" />
                <span>Side-by-Side Stock Comparison</span>
              </h2>
              <span className="text-[11px] text-slate-400">
                Routes known Indian tickers to NSE and US tickers to NASDAQ automatically • Period:{" "}
                <strong className="text-slate-200">{prefs.analysis_period}</strong>
              </span>
            </div>

            <form onSubmit={handleCompareStocks} className="flex flex-col sm:flex-row gap-2.5">
              <input
                type="text"
                value={compareTickers}
                onChange={(e) => setCompareTickers(e.target.value)}
                placeholder="Compare tickers (e.g. TCS, INFY, WIPRO, MSFT, AAPL)"
                className="flex-1 px-3.5 py-2.5 rounded-lg bg-[#06071A] border border-white/15 focus:border-[#E6C27A]/60 outline-none text-sm uppercase text-white placeholder:normal-case"
              />
              <button
                type="submit"
                disabled={runningResearch}
                className="px-5 py-2.5 rounded-lg bg-[#682EC7] hover:bg-[#5823ad] border border-[#E6C27A]/40 text-[#F5D793] text-xs sm:text-sm font-semibold disabled:opacity-60 transition"
              >
                {runningResearch ? "Comparing..." : "Compare Stocks"}
              </button>
            </form>

            {comparisonResults.length > 0 && (
              <div className="space-y-4">
                <InteractiveComparisonLineChart results={comparisonResults} />

                <div className="overflow-x-auto rounded-xl border border-[#E6C27A]/15 bg-[#06071A]">
                  <table className="w-full text-left text-xs sm:text-sm">
                    <thead className="border-b border-[#E6C27A]/15 text-[11px] uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="py-3 px-4">Company</th>
                        <th className="py-3 px-4">Ticker</th>
                        <th className="py-3 px-4">Market</th>
                        <th className="py-3 px-4">Latest Close</th>
                        <th className="py-3 px-4">Return</th>
                        <th className="py-3 px-4">Volatility</th>
                        <th className="py-3 px-4">Conviction</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/10">
                      {comparisonResults.map((row) => {
                        const ret = Number(row.period_return_pct ?? 0);
                        return (
                          <tr key={row.symbol} className="hover:bg-white/[0.03]">
                            <td className="py-3 px-4 font-medium text-white">
                              {row.company_name}
                            </td>
                            <td className="py-3 px-4 font-mono text-[#E6C27A]">{row.symbol}</td>
                            <td className="py-3 px-4 text-slate-300">{row.market}</td>
                            <td className="py-3 px-4 text-slate-200">
                              {row.currency ? `${row.currency} ` : ""}
                              {row.latest_close}
                            </td>
                            <td
                              className={`py-3 px-4 font-medium ${
                                ret >= 0 ? "text-[#F5D793]" : "text-rose-400"
                              }`}
                            >
                              {ret >= 0 ? "+" : ""}
                              {ret.toFixed(2)}%
                            </td>
                            <td className="py-3 px-4 text-slate-300">
                              {Number(row.volatility_pct ?? 0).toFixed(2)}%
                            </td>
                            <td className="py-3 px-4 text-xs text-[#F5D793]">{row.conviction}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  );
}