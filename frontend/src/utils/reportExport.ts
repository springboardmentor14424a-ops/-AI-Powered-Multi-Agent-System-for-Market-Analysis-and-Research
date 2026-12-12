import type {
  CompanyProfile,
  FundamentalAnalysis,
  NewsSentimentAnalysis,
  PriceHistoryResponse,
  RiskAnalysis,
  StockSearchResult,
  TechnicalAnalysis,
} from "../types";

export function triggerBlobDownload(filename: string, content: string, mimeType = "text/plain;charset=utf-8"): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function safeFileStem(ticker: string): string {
  return (ticker || "stock").replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^_+|_+$/g, "") || "stock";
}

interface DashboardReportInput {
  stock: StockSearchResult;
  period: string;
  profile: CompanyProfile | null;
  pricesData: PriceHistoryResponse | null;
  technical: TechnicalAnalysis | null;
  fundamentals: FundamentalAnalysis | null;
  risk?: RiskAnalysis | null;
  newsSentiment?: NewsSentimentAnalysis | null;
}

export function buildDashboardReportMarkdown({
  stock,
  period,
  profile,
  pricesData,
  technical,
  fundamentals,
  risk = null,
  newsSentiment = null,
}: DashboardReportInput): string {
  const lines: string[] = [];
  const companyName = profile?.company_name || stock.company_name || stock.ticker;
  const generated = new Date().toISOString().slice(0, 10);
  const sym = stock.market === "US" || stock.market === "NASDAQ" || stock.market === "NYSE" ? "$" : "₹";

  lines.push(`# Multi-Agent Equity Research Report: ${companyName} (${stock.ticker})`);
  lines.push("");
  lines.push(`- **Market:** ${stock.market}`);
  lines.push(`- **Analysis Period:** ${period}`);
  lines.push(`- **Generated:** ${generated}`);
  if (profile?.sector || profile?.industry) {
    lines.push(`- **Sector / Industry:** ${profile.sector || "—"} / ${profile.industry || "—"}`);
  }
  lines.push("");
  lines.push("## All-Agent Executive Summary");
  lines.push(
    `- **Technical Analysis Agent:** ${
      technical ? `${technical.trend_signal} (${technical.stance}, Score: ${technical.score >= 0 ? "+" : ""}${technical.score.toFixed(2)})` : "Unavailable / Not Loaded"
    }`
  );
  lines.push(
    `- **Fundamental Analysis Agent:** ${
      fundamentals ? `${fundamentals.stance} (Score: ${fundamentals.score >= 0 ? "+" : ""}${fundamentals.score.toFixed(2)})` : "Unavailable / Not Loaded"
    }`
  );
  lines.push(
    `- **Risk Analysis Agent:** ${
      risk
        ? `${risk.label}${risk.score != null ? ` (Score: ${risk.score >= 0 ? "+" : ""}${risk.score.toFixed(2)})` : ""}`
        : "Unavailable / Not Loaded"
    }`
  );
  lines.push(
    `- **News & Sentiment Analysis Agent:** ${
      newsSentiment ? `${newsSentiment.label} (Score: ${newsSentiment.score >= 0 ? "+" : ""}${newsSentiment.score.toFixed(2)}, ${newsSentiment.counts.total} articles)` : "Unavailable / Not Loaded"
    }`
  );
  lines.push("");

  // Price & Provenance
  if (pricesData) {
    const lastRow = pricesData.rows[pricesData.rows.length - 1];
    lines.push("## Market Data & OHLCV Summary");
    lines.push(`- **Source:** ${pricesData.provenance.source} (retrieved ${pricesData.provenance.retrieved_at || "offline"})`);
    lines.push(`- **Window:** ${pricesData.quality.first_date || "—"} to ${pricesData.quality.last_date || "—"} (${pricesData.quality.rows} sessions)`);
    if (lastRow) {
      lines.push(
        `- **Latest Close (${lastRow.date}):** ${sym}${lastRow.close.toFixed(2)} | High: ${lastRow.high != null ? sym + lastRow.high.toFixed(2) : "—"} | Low: ${lastRow.low != null ? sym + lastRow.low.toFixed(2) : "—"} | Volume: ${lastRow.volume?.toLocaleString() ?? "—"}`
      );
    }
    lines.push(`- **Data Validation Status:** ${pricesData.quality.status.toUpperCase()}`);
    for (const chk of pricesData.quality.checks.filter((c) => !c.passed)) {
      lines.push(`  - [${chk.severity.toUpperCase()}] ${chk.label}: ${chk.detail}`);
    }
    lines.push("");
  }

  // Technical Analysis
  if (technical) {
    const ind = technical.indicators;
    const tm = technical.trend_metrics;
    const vol = technical.volatility;
    lines.push("## Technical Analysis Agent");
    lines.push(`- **Trend Signal:** ${technical.trend_signal} (Score: ${technical.score >= 0 ? "+" : ""}${technical.score.toFixed(2)}, Stance: ${technical.stance})`);
    lines.push(`- **As Of:** ${technical.as_of}`);
    lines.push(`- **Summary:** ${technical.explanation}`);
    lines.push("");
    lines.push("### Key Technical Indicators");
    lines.push(`- **Window Return:** ${tm.period_return != null ? `${(tm.period_return * 100).toFixed(2)}%` : "—"} (${tm.first_close ?? "—"} → ${tm.last_close ?? "—"})`);
    lines.push(`- **SMA (20 / 50 / 200):** ${ind.sma20?.toFixed(2) ?? "—"} / ${ind.sma50?.toFixed(2) ?? "—"} / ${ind.sma200?.toFixed(2) ?? "—"}`);
    lines.push(`- **EMA (12 / 26 / 50):** ${ind.ema12?.toFixed(2) ?? "—"} / ${ind.ema26?.toFixed(2) ?? "—"} / ${ind.ema50?.toFixed(2) ?? "—"}`);
    lines.push(`- **RSI (14):** ${ind.rsi14?.toFixed(1) ?? "—"}`);
    lines.push(`- **MACD (12, 26, 9):** Line ${ind.macd?.toFixed(2) ?? "—"} | Signal ${ind.macd_signal?.toFixed(2) ?? "—"} | Histogram ${ind.macd_hist?.toFixed(2) ?? "—"}`);
    lines.push(
      `- **Historical Volatility:** ${vol.period_annual_volatility != null ? `${(vol.period_annual_volatility * 100).toFixed(1)}%` : "—"} annualised (${vol.regime} regime; 20D rolling: ${vol.rolling_20d_volatility != null ? `${(vol.rolling_20d_volatility * 100).toFixed(1)}%` : "—"})${ind.atr14 != null ? ` | ATR (14): ${sym}${ind.atr14.toFixed(2)}` : ""}`
    );
    if (technical.ml_probabilities || technical.ml_trajectory) {
      lines.push("");
      lines.push("### ML Regime Probabilities & Future Trajectory");
      if (technical.ml_probabilities) {
        const mp = technical.ml_probabilities;
        lines.push(
          `- **Regime Probabilities (${mp.horizon_days}D horizon):** Upward ${(mp.upward * 100).toFixed(2)}% | Mixed ${(mp.mixed * 100).toFixed(2)}% | Downward ${(mp.downward * 100).toFixed(2)}%`
        );
      }
      if (technical.ml_trajectory) {
        const mt = technical.ml_trajectory;
        lines.push(
          `- **Projected ${mt.horizon_days}-Day Close:** ${sym}${mt.projected_end_close.toFixed(2)} (${mt.projected_return >= 0 ? "+" : ""}${(mt.projected_return * 100).toFixed(2)}%)`
        );
      }
    }
    lines.push("");
    lines.push("### Predefined Technical Conditions");
    for (const c of technical.conditions) {
      lines.push(`- **${c.name} [${c.signal}]:** ${c.summary}`);
    }
    lines.push("");
    lines.push(`> *${technical.disclaimer}*`);
    lines.push("");
  }

  // Fundamental Analysis
  if (fundamentals) {
    lines.push("## Fundamental Analysis Agent");
    lines.push(`- **Stance:** ${fundamentals.stance} (Score: ${fundamentals.score >= 0 ? "+" : ""}${fundamentals.score.toFixed(2)})`);
    if (fundamentals.as_of) lines.push(`- **Fiscal Period End:** ${fundamentals.as_of}`);
    if (fundamentals.summary_points.length > 0) {
      lines.push("");
      lines.push("### Findings");
      for (const pt of fundamentals.summary_points) {
        lines.push(`- ${pt}`);
      }
    }
    if (fundamentals.ratios.length > 0) {
      lines.push("");
      lines.push("### Financial Ratios");
      for (const r of fundamentals.ratios) {
        lines.push(`- **${r.name}:** ${r.formatted} (${r.formula})`);
      }
    }
    if (fundamentals.peer_comparison?.comparisons?.length > 0) {
      lines.push("");
      lines.push("### Peer Comparison");
      for (const p of fundamentals.peer_comparison.comparisons) {
        lines.push(`- **${p.label}:** ${p.explanation}`);
      }
    }
    if (fundamentals.data_quality.length > 0) {
      lines.push("");
      lines.push("### Fundamental Data Quality Flags");
      for (const dq of fundamentals.data_quality) {
        lines.push(`- [${dq.severity.toUpperCase()}] ${dq.message}`);
      }
    }
    lines.push("");
  }

  // Risk Analysis
  if (risk) {
    const rm = risk.metrics || {};
    lines.push("## Risk Analysis Agent");
    lines.push(
      `- **Risk Assessment:** ${risk.label}${
        risk.score != null ? ` (Score: ${risk.score >= 0 ? "+" : ""}${risk.score.toFixed(2)})` : ""
      }`
    );
    lines.push(
      `- **Annualised Volatility:** ${rm.annual_volatility != null ? `${(rm.annual_volatility * 100).toFixed(1)}%` : "—"} | **Max Drawdown:** ${rm.max_drawdown != null ? `${(rm.max_drawdown * 100).toFixed(1)}%` : "—"} | **1-Day 95% VaR:** ${rm.var95_1d != null ? `${(rm.var95_1d * 100).toFixed(2)}%` : "—"}`
    );
    if (rm.beta != null) {
      lines.push(`- **Market Beta${rm.benchmark_symbol ? ` vs ${rm.benchmark_symbol}` : ""}:** ${rm.beta.toFixed(2)}`);
    }
    if (rm.vol_index != null) {
      lines.push(
        `- **${rm.vol_index_name || "Volatility Index"}:** ${rm.vol_index.toFixed(1)}${rm.vol_index_as_of ? ` (as of ${rm.vol_index_as_of})` : ""}`
      );
    }
    if (risk.summary_points.length > 0) {
      lines.push("");
      lines.push("### Findings");
      for (const pt of risk.summary_points) {
        lines.push(`- ${pt}`);
      }
    }
    if (risk.warnings.length > 0) {
      lines.push("");
      lines.push("### Risk Warnings");
      for (const w of risk.warnings) {
        lines.push(`- ${w}`);
      }
    }
    lines.push("");
    lines.push(`> *${risk.disclaimer}*`);
    lines.push("");
  }

  // News & Sentiment Analysis
  if (newsSentiment) {
    lines.push("## News & Sentiment Analysis Agent");
    lines.push(
      `- **Overall Sentiment:** ${newsSentiment.label} (Score: ${newsSentiment.score >= 0 ? "+" : ""}${newsSentiment.score.toFixed(2)})`
    );
    lines.push(
      `- **Coverage (${newsSentiment.date_range.start} to ${newsSentiment.date_range.end}):** ${newsSentiment.counts.total} articles (${newsSentiment.counts.positive} positive, ${newsSentiment.counts.neutral} neutral, ${newsSentiment.counts.negative} negative)`
    );
    if (newsSentiment.corporate_events.length > 0) {
      lines.push("");
      lines.push("### Key Corporate Events & Announcements");
      for (const ev of newsSentiment.corporate_events.slice(0, 6)) {
        const link = ev.url ? ` — ${ev.url}` : "";
        lines.push(`- **[${ev.category_label}] ${ev.title}** (${ev.publisher}, ${ev.date}, ${ev.sentiment})${link}`);
        lines.push(`  - *Investor impact:* ${ev.investor_impact}`);
      }
    }
    if (newsSentiment.conflicts_and_uncertainties.length > 0) {
      lines.push("");
      lines.push("### Conflicting Reports & Uncertain Information");
      for (const c of newsSentiment.conflicts_and_uncertainties) {
        lines.push(`- **${c.title}:** ${c.detail}`);
      }
    }
    lines.push("");
  }

  lines.push("---");
  lines.push(
    "Data & Research Disclaimer: External market prices, financial statements, and company profiles come from third-party feeds and may be delayed, incomplete, or contain discrepancies — data cannot be guaranteed 100% accurate. Technical indicators describe historical market conditions and are not guaranteed predictions. For education and research only, not financial advice."
  );

  return lines.join("\n");
}
