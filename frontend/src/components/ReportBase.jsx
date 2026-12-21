import { useRef } from "react";

const box = { padding: "12px 14px", marginBottom: 12, borderRadius: 12, border: "1px solid #e0dcff" };
const cell = { border: "1px solid #ccc", padding: "6px 8px", textAlign: "left", verticalAlign: "top" };
const table = { width: "100%", borderCollapse: "collapse" };
const pdfButton = {
  background: "linear-gradient(90deg, #7c3aed, #2563eb)",
  color: "#fff",
  border: "none",
  borderRadius: 10,
  padding: "12px 22px",
  fontSize: 15,
  fontWeight: 700,
  cursor: "pointer",
  boxShadow: "0 0 18px rgba(124, 58, 237, 0.65)",
  marginBottom: 14,
};
const badgeColours = {
  Fact: { background: "#dcfce7", color: "#166534" },
  Calculated: { background: "#dbeafe", color: "#1e40af" },
  Interpretation: { background: "#fef3c7", color: "#92400e" },
};
const SKIP = ["chart_data", "future_estimate"]; // too long for a report
const label = (key) => key.replace(/_/g, " ");

// Small coloured tag that says what kind of information a section holds
function Badge({ kind }) {
  return (
    <span
      style={{
        ...badgeColours[kind],
        fontSize: 11,
        fontWeight: 700,
        padding: "2px 8px",
        borderRadius: 8,
        marginLeft: 8,
      }}
    >
      {kind}
    </span>
  );
}

// Turns an agent's result into simple [name, value] rows
function toRows(value, name = "", depth = 0) {
  if (value === null || value === undefined) return [[name, "Not available"]];
  if (Array.isArray(value)) {
    const items = value.slice(0, 5).map((v) => (typeof v === "object" && v ? v.title : v)).filter(Boolean);
    return items.length ? [[name, items.join("; ")]] : [];
  }
  if (typeof value === "object") {
    if (depth > 2) return [];
    return Object.entries(value)
      .filter(([key]) => !SKIP.includes(key))
      .flatMap(([key, v]) => toRows(v, name ? `${name}: ${label(key)}` : label(key), depth + 1));
  }
  if (typeof value === "boolean") return [[name, value ? "Yes" : "No"]];
  return [[name, String(value)]];
}

function Table({ head, rows }) {
  return (
    <table style={table}>
      <thead>
        <tr>{head.map((h) => <th key={h} style={cell}>{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>{row.map((v, j) => <td key={j} style={cell}>{v}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------- Helpers ----------
const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const fmt = (v) => (isNum(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "Not available");
const fmtBillion = (v) => (isNum(v) ? `${(v / 1e9).toLocaleString("en-IN", { maximumFractionDigits: 2 })} billion` : "Not available");
const fmtPct = (v) => (isNum(v) ? `${fmt(v)}%` : "Not available");
const rupees = (v) => (isNum(v) ? `Rs ${fmt(v)}` : "Not available");

// Makes a date like 2026-12-18T10:00:00Z easy to read; shows the original text if it cannot be read
function fmtDate(value) {
  if (!value) return "Not available";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

// Shows a web link as clickable text (the address is also printed, so it is visible in the PDF).
// Only real web addresses become links.
function SourceLink({ url }) {
  if (!url) return "No link";
  if (!/^https?:\/\//i.test(url)) return <span style={{ fontSize: 10, wordBreak: "break-all" }}>{url}</span>;
  return (
    <a href={url} target="_blank" rel="noreferrer" style={{ fontSize: 10, wordBreak: "break-all" }}>
      {url}
    </a>
  );
}

// Takes {date: value, ...} and returns the most recent year with a real number
function latest(series) {
  if (!series || typeof series !== "object") return null;
  const dates = Object.keys(series).filter((d) => isNum(series[d])).sort();
  if (!dates.length) return null;
  const date = dates[dates.length - 1];
  return { date, value: series[date] };
}

// Plain-English reading, written by fixed rules from the numbers (nothing is invented)
function interpretFundamental(r) {
  const lines = [];

  const growth = latest(r.revenue_analysis?.growth_percent);
  if (growth) {
    const g = growth.value;
    const word = g >= 10 ? "strong growth" : g >= 0 ? "modest growth" : "a fall in revenue";
    lines.push(`Revenue: ${fmt(g)}% change in the latest year (${growth.date}), which is ${word}.`);
  }

  const net = latest(r.profitability_analysis?.net_margin_percent);
  if (net) {
    const m = net.value;
    const word = m >= 15 ? "a high" : m >= 5 ? "a moderate" : "a thin";
    lines.push(`Profitability: the company keeps about ${fmt(m)} of every 100 of revenue as net profit, which is ${word} margin.`);
  }

  const roe = latest(r.debt_stability_analysis?.roe_percent);
  if (roe) {
    const v = roe.value;
    const word = v >= 15 ? "strong" : v >= 8 ? "moderate" : "weak";
    lines.push(`Return on equity is ${fmt(v)}%, which is ${word} use of shareholders' money.`);
  }

  const de = latest(r.debt_stability_analysis?.debt_to_equity);
  if (de) {
    const v = de.value;
    const word = v < 0.5 ? "low" : v <= 1.5 ? "moderate" : "high";
    lines.push(`Debt: debt-to-equity is ${fmt(v)}, which is ${word} borrowing compared with the company's own money.`);
  }

  const pe = r.valuation_analysis?.pe_ratio;
  if (isNum(pe)) {
    lines.push(`Valuation: a P/E of ${fmt(pe)} means investors pay about ${fmt(pe)} for every 1 of yearly profit.`);
  }

  return lines;
}

// Fundamental analysis section (Module 8, features 2 and 8)
function FundamentalSection({ section }) {
  if (!section || section.status !== "ok") {
    return (
      <div style={box}>
        <h5>Fundamental analysis<Badge kind="Calculated" /></h5>
        <p>Fundamental analysis is unavailable: {section?.reason || "no result"}</p>
      </div>
    );
  }
  const r = section.result;
  const revenue = latest(r.revenue_analysis?.revenue);
  const growth = latest(r.revenue_analysis?.growth_percent);
  const gross = latest(r.profitability_analysis?.gross_margin_percent);
  const oper = latest(r.profitability_analysis?.operating_margin_percent);
  const net = latest(r.profitability_analysis?.net_margin_percent);
  const netGrowth = latest(r.profitability_analysis?.net_income_growth_percent);
  const roe = latest(r.debt_stability_analysis?.roe_percent);
  const de = latest(r.debt_stability_analysis?.debt_to_equity);
  const netDebt = latest(r.debt_stability_analysis?.net_debt);
  const liab = latest(r.debt_stability_analysis?.liabilities_to_assets_percent);
  const current = latest(r.debt_stability_analysis?.current_ratio);

  const row = (name, item, formatter = fmt) => [
    name,
    item ? formatter(item.value) : "Not available",
    item ? item.date : "-",
  ];

  const rows = [
    row("Revenue", revenue, fmtBillion),
    row("Revenue growth (%)", growth),
    row("Gross margin (%)", gross),
    row("Operating margin (%)", oper),
    row("Net margin (%)", net),
    row("Net profit growth (%)", netGrowth),
    row("Return on equity (%)", roe),
    row("Debt-to-equity", de),
    row("Net debt", netDebt, fmtBillion),
    row("Liabilities to assets (%)", liab),
    row("Current ratio", current),
    ["P/E ratio", fmt(r.valuation_analysis?.pe_ratio), "Latest price"],
    ["P/B ratio", fmt(r.valuation_analysis?.pb_ratio), "Latest price"],
  ];

  const reading = interpretFundamental(r);
  const history = r.historical_comparison?.summary || [];
  const peers = r.peer_comparison?.versus_peer_average || [];
  const peerNames = r.peer_comparison?.peers || [];
  const issues = r.data_issues || [];

  return (
    <div style={box}>
      <h5>Fundamental analysis<Badge kind="Calculated" /></h5>

      <p><strong>Key numbers (latest financial year)</strong></p>
      <Table head={["Measure", "Value", "Year-end"]} rows={rows} />

      <p style={{ marginTop: 12 }}>
        <strong>What the numbers suggest</strong><Badge kind="Interpretation" />
      </p>
      {reading.length ? <ul>{reading.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Not enough data for a reading.</p>}
      <p style={{ fontSize: 11 }}>
        This reading is written by fixed rules of thumb from the numbers above. It is not investment advice.
      </p>

      <p><strong>Oldest year compared with latest year</strong><Badge kind="Calculated" /></p>
      {history.length ? <ul>{history.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Not available.</p>}

      <p>
        <strong>Compared with peers{peerNames.length ? ` (${peerNames.join(", ")})` : ""}</strong>
        <Badge kind="Calculated" />
      </p>
      {peers.length ? <ul>{peers.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>{r.peer_comparison?.note || "Not available."}</p>}

      <p><strong>Data limitations</strong></p>
      {issues.length ? <ul>{issues.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>No data issues found.</p>}

      <p style={{ fontSize: 11 }}>
        Source: {r.source?.name || "Not available"} ({r.source?.url || "no link"}). Retrieved at: {r.source?.retrieved_at || "not available"}.
        Analysis generated at: {r.generated_at || "not available"}.
      </p>
    </div>
  );
}

// Technical analysis section (Module 8, feature 3)
function TechnicalSection({ section }) {
  if (!section || section.status !== "ok") {
    return (
      <div style={box}>
        <h5>Technical analysis<Badge kind="Calculated" /></h5>
        <p>Technical analysis is unavailable: {section?.reason || "no result"}</p>
      </div>
    );
  }
  const r = section.result;
  const ind = r.indicators || {};
  const trend = r.price_trend || {};
  const vol = r.volatility || {};
  const cond = r.technical_conditions || {};
  const conditions = Array.isArray(cond.conditions) ? cond.conditions : [];

  const indicatorRows = [
    ["Latest closing price", fmt(ind.latest_close)],
    ["20-day simple moving average (SMA)", fmt(ind.sma20)],
    ["50-day simple moving average (SMA)", fmt(ind.sma50)],
    ["20-day exponential moving average (EMA)", fmt(ind.ema20)],
    ["RSI (14 days, scale 0 to 100)", fmt(ind.rsi14)],
    ["MACD line", fmt(ind.macd)],
    ["MACD signal line", fmt(ind.macd_signal)],
    ["MACD histogram", fmt(ind.macd_histogram)],
  ];

  const movementRows = [
    ["Price change, last 1 month", fmtPct(trend.change_1m_pct)],
    ["Price change, last 3 months", fmtPct(trend.change_3m_pct)],
    ["Price change, whole period", fmtPct(trend.change_period_pct)],
    ["Trend label", trend.trend || "Not available"],
    ["Volatility, last 30 days (yearly rate)", fmtPct(vol.volatility_30d_pct)],
    ["Volatility, whole period (yearly rate)", fmtPct(vol.volatility_period_pct)],
    ["Volatility level", vol.volatility_label || "Not available"],
  ];

  return (
    <div style={box}>
      <h5>Technical analysis<Badge kind="Calculated" /></h5>

      <p><strong>Key indicators</strong></p>
      <Table head={["Indicator", "Value"]} rows={indicatorRows} />

      <p style={{ marginTop: 12 }}><strong>Price movement and volatility</strong></p>
      <Table head={["Measure", "Value"]} rows={movementRows} />
      {trend.reason ? <p style={{ fontSize: 11 }}>Note: {trend.reason}.</p> : null}

      <p style={{ marginTop: 12 }}>
        <strong>What the indicators suggest</strong><Badge kind="Interpretation" />
      </p>
      <p>
        Overall signal: <strong>{cond.overall_signal || "Not available"}</strong>
        {isNum(cond.bullish_count) && isNum(cond.bearish_count)
          ? ` (${cond.bullish_count} bullish and ${cond.bearish_count} bearish out of 3 trend rules)`
          : ""}
      </p>
      {conditions.length ? (
        <Table
          head={["Rule", "Signal", "Meaning"]}
          rows={conditions.map((c) => [c.name, c.signal, c.explanation])}
        />
      ) : (
        <p>No signals available.</p>
      )}
      <p style={{ fontSize: 11 }}>
        These signals come from fixed rules (for example, price above or below its 20-day average). {r.disclaimer || ""}
      </p>

      <p style={{ fontSize: 11 }}>
        Source: {r.source || "Not available"} ({r.period || "-"} of daily prices). Retrieved at: {r.retrieved_at || "not available"}.
      </p>
    </div>
  );
}

// News and sentiment section (Module 8, features 4 and 7)
function NewsSection({ section }) {
  if (!section || section.status !== "ok") {
    return (
      <div style={box}>
        <h5>News and sentiment<Badge kind="Fact" /></h5>
        <p>News and sentiment is unavailable: {section?.reason || "no result"}</p>
      </div>
    );
  }
  const r = section.result;
  const counts = r.sentiment_counts || {};
  const stories = Array.isArray(r.stories) ? r.stories : [];
  const keyEvents = Array.isArray(r.key_events) ? r.key_events : [];
  const conflicts = Array.isArray(r.conflicts) ? r.conflicts : [];
  const uncertain = Array.isArray(r.uncertain_reports) ? r.uncertain_reports : [];
  const announcements = Array.isArray(r.announcements) ? r.announcements : [];

  const countText = `${counts.Positive ?? 0} positive, ${counts.Negative ?? 0} negative and ${counts.Neutral ?? 0} neutral`;

  return (
    <div style={box}>
      <h5>News and sentiment<Badge kind="Fact" /></h5>

      <p><strong>Sentiment summary</strong><Badge kind="Calculated" /></p>
      <Table
        head={["Measure", "Value"]}
        rows={[
          ["Stories checked", fmt(r.news_count)],
          ["Positive stories", fmt(counts.Positive ?? 0)],
          ["Negative stories", fmt(counts.Negative ?? 0)],
          ["Neutral stories", fmt(counts.Neutral ?? 0)],
          ["Overall sentiment", r.overall_sentiment || "Not available"],
        ]}
      />

      <p style={{ marginTop: 12 }}>
        <strong>What the news suggests</strong><Badge kind="Interpretation" />
      </p>
      <p>
        Overall news sentiment is <strong>{r.overall_sentiment || "not available"}</strong>: {countText} stories out of {fmt(r.news_count)}.
      </p>
      <p style={{ fontSize: 11 }}>
        Sentiment is estimated by counting positive and negative words in each headline and summary, so it can be wrong.
        It does not read the full article.
      </p>

      <p><strong>Headlines with source links</strong><Badge kind="Fact" /></p>
      {stories.length ? (
        <Table
          head={["Date", "Headline", "Source", "Sentiment", "Event type", "Link"]}
          rows={stories.map((s) => [
            fmtDate(s.date),
            s.title || "Untitled",
            s.source || "Not available",
            s.sentiment || "-",
            s.event_type || "-",
            <SourceLink key="l" url={s.link} />,
          ])}
        />
      ) : (
        <p>No recent news stories were found.</p>
      )}

      <p style={{ marginTop: 12 }}><strong>Key events</strong></p>
      {keyEvents.length ? (
        <ul>
          {keyEvents.map((e, i) => (
            <li key={i}>
              {e.title} ({e.event_type}, {e.sentiment}). {e.why_it_matters}
            </li>
          ))}
        </ul>
      ) : (
        <p>No key events found in the recent news.</p>
      )}

      <p><strong>Conflicting news reports</strong></p>
      {conflicts.length ? <ul>{conflicts.map((c, i) => <li key={i}>{c}</li>)}</ul> : <p>No conflicting news reports found.</p>}

      <p><strong>Reports that may not be confirmed</strong></p>
      {uncertain.length ? (
        <>
          <ul>{uncertain.map((u, i) => <li key={i}>{u}</li>)}</ul>
          <p style={{ fontSize: 11 }}>
            These headlines use wording such as "may", "could" or "plans", so they describe possibilities, not confirmed facts.
          </p>
        </>
      ) : (
        <p>None found.</p>
      )}

      <p><strong>Official company announcements (NSE India)</strong><Badge kind="Fact" /></p>
      {announcements.length ? (
        <Table
          head={["Date", "Subject and summary", "Type", "Link"]}
          rows={announcements.map((a) => [
            fmtDate(a.date),
            `${a.subject || "Not available"}${a.summary ? ` - ${a.summary}` : ""}`,
            a.event_type || "-",
            <SourceLink key="l" url={a.link} />,
          ])}
        />
      ) : (
        <p>
          No official announcements were returned.
          {r.announcements_note ? ` ${r.announcements_note}` : ""}
        </p>
      )}

      <p style={{ fontSize: 11 }}>
        Sources: {r.source || "Not available"} (news) and {r.announcements_source || "NSE India"} (announcements).
        Generated at: {r.generated_at || "not available"}.
      </p>
    </div>
  );
}

// Plain-English reading of the risk numbers, written by fixed rules (nothing is invented)
function interpretRisk(r) {
  const lines = [];
  const vol = r.volatility || {};
  const dd = r.drawdown || {};
  const inv = dd.if_5000_rupees_was_invested_at_the_start || {};
  const fs = r.financial_and_sector || {};
  const scen = r.alternative_scenarios || {};

  if (vol.level) {
    lines.push(
      `Volatility is ${String(vol.level).toLowerCase()}: the price has recently moved at a yearly rate of about ${fmt(vol.last_30_days_percent_a_year)}% ` +
        `(${fmt(vol.past_year_percent_a_year)}% over the past year). Higher means a less steady price.`
    );
  }
  if (isNum(dd.maximum_drawdown_percent)) {
    lines.push(
      `Biggest fall: in the past year the price dropped about ${fmt(Math.abs(dd.maximum_drawdown_percent))}% from its high point to a later low ` +
        `(from ${dd.fell_from} to ${dd.fell_to}).`
    );
  }
  if (isNum(inv.latest_value)) {
    lines.push(
      `Rs 5,000 invested at the start (${inv.start_date}) would be worth about Rs ${fmt(inv.latest_value)} now, ` +
        `and ranged between Rs ${fmt(inv.lowest_value)} and Rs ${fmt(inv.highest_value)} on the way.`
    );
  }
  if (isNum(fs.debt_to_equity)) {
    const v = fs.debt_to_equity;
    const word = v < 0.5 ? "low" : v <= 1.5 ? "moderate" : "high";
    lines.push(`Borrowing: debt is ${fmt(v)} times shareholders' money, which is ${word}.`);
  }
  const month = scen.one_month;
  if (month && isNum(month.downside_case_at_end) && isNum(scen.latest_price) && scen.latest_price) {
    const fall = (1 - month.downside_case_at_end / scen.latest_price) * 100;
    lines.push(
      `Bad-case picture: in the downside case the price could be about ${fmt(month.downside_case_at_end)} in one month ` +
        `(about ${fmt(fall)}% lower than today). This is an illustration, not a prediction.`
    );
  }
  return lines;
}

// Risk assessment section (Module 8, features 5 and 8)
function RiskSection({ section }) {
  if (!section || section.status !== "ok") {
    return (
      <div style={box}>
        <h5>Risk assessment<Badge kind="Calculated" /></h5>
        <p>Risk assessment is unavailable: {section?.reason || "no result"}</p>
      </div>
    );
  }
  const r = section.result;
  const vol = r.volatility || {};
  const dd = r.drawdown || {};
  const inv = dd.if_5000_rupees_was_invested_at_the_start || {};
  const fs = r.financial_and_sector || {};
  const scen = r.alternative_scenarios || {};
  const terms = r.uncertainty_and_limitations?.meaning_of_terms || {};
  const limits = Array.isArray(r.uncertainty_and_limitations?.limits) ? r.uncertainty_and_limitations.limits : [];
  const missing = Array.isArray(r.missing_or_outdated) ? r.missing_or_outdated : [];
  const financialRisks = Array.isArray(fs.financial_risks) ? fs.financial_risks : [];
  const sectorRisks = Array.isArray(fs.common_sector_risks) ? fs.common_sector_risks : [];

  const riskRows = [
    ["Volatility level", vol.level || vol.status || "Not available"],
    ["Volatility, last 30 days (yearly rate)", fmtPct(vol.last_30_days_percent_a_year)],
    ["Volatility, past year (yearly rate)", fmtPct(vol.past_year_percent_a_year)],
    ["Maximum drawdown (biggest fall)", isNum(dd.maximum_drawdown_percent) ? fmtPct(dd.maximum_drawdown_percent) : dd.status || "Not available"],
    ["Fell from", dd.fell_from || "Not available"],
    ["Fell to", dd.fell_to || "Not available"],
    ["Rs 5,000 invested at the start: lowest value", rupees(inv.lowest_value)],
    ["Rs 5,000 invested at the start: highest value", rupees(inv.highest_value)],
    ["Rs 5,000 invested at the start: latest value", rupees(inv.latest_value)],
  ];

  const latestPrice = scen.latest_price;
  const vsToday = (v) =>
    isNum(v) && isNum(latestPrice) && latestPrice ? `${fmt((v / latestPrice - 1) * 100)}%` : "-";
  const scenarioRows = [["one_week", "1 week"], ["one_month", "1 month"]]
    .filter(([key]) => scen[key])
    .map(([key, name]) => [
      name,
      fmt(scen[key].trend_estimate_at_end),
      vsToday(scen[key].trend_estimate_at_end),
      fmt(scen[key].downside_case_at_end),
      vsToday(scen[key].downside_case_at_end),
    ]);

  const reading = interpretRisk(r);

  return (
    <div style={box}>
      <h5>Risk assessment<Badge kind="Calculated" /></h5>

      <p><strong>Risk numbers (past year of prices)</strong></p>
      <Table head={["Measure", "Value"]} rows={riskRows} />
      <p style={{ fontSize: 11 }}>
        Maximum drawdown formula: {dd.formula || "(price - highest price so far) / highest price so far x 100"}.
        Volatility is taken from the Technical Analysis Agent.
      </p>

      <p style={{ marginTop: 12 }}>
        <strong>What the risk numbers suggest</strong><Badge kind="Interpretation" />
      </p>
      {reading.length ? <ul>{reading.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Not enough data for a reading.</p>}

      <p><strong>Financial risks found</strong><Badge kind="Interpretation" /></p>
      {financialRisks.length ? <ul>{financialRisks.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Not available.</p>}

      <p><strong>Common risks for the {fs.sector || "company's"} sector</strong><Badge kind="Interpretation" /></p>
      {sectorRisks.length ? <ul>{sectorRisks.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Not available.</p>}
      <p style={{ fontSize: 11 }}>
        The sector risks are general notes for the whole industry. They are not specific to this company.
      </p>

      <p><strong>Alternative scenarios (what-if pictures, not predictions)</strong><Badge kind="Calculated" /></p>
      {scenarioRows.length ? (
        <>
          <Table
            head={["Time ahead", "Trend estimate", "Change from today", "Downside case", "Change from today"]}
            rows={scenarioRows}
          />
          <p style={{ fontSize: 11 }}>
            Today's price: {fmt(latestPrice)}. {scen.note || "Illustrations only. The price can move more than the downside case."}
          </p>
        </>
      ) : (
        <p>{scen.status || "Scenarios are not available."}</p>
      )}

      <p><strong>Missing or outdated information</strong><Badge kind="Fact" /></p>
      {missing.length ? (
        <ul>{missing.map((l, i) => <li key={i}>{String(l).includes("OUTDATED") ? <strong>{l}</strong> : l}</li>)}</ul>
      ) : (
        <p>Nothing missing or outdated was found.</p>
      )}
      <p style={{ fontSize: 11 }}>Information more than 30 days old is marked OUTDATED.</p>

      <p><strong>Uncertainty and limitations</strong></p>
      {limits.length ? <ul>{limits.map((l, i) => <li key={i}>{l}</li>)}</ul> : null}
      {Object.keys(terms).length ? (
        <Table head={["Term", "What it means"]} rows={Object.entries(terms).map(([k, v]) => [k, v])} />
      ) : null}

      <p style={{ fontSize: 11 }}>
        Built from the Technical, Fundamental and News agents' results (Yahoo Finance). Retrieved at: {r.retrieved_at || "not available"}.
      </p>
    </div>
  );
}

// Conflicting findings section (Module 8, feature 6): brings every conflict together in one place
function ConflictsSection({ report }) {
  const riskOk = report.sections.risk?.status === "ok";
  const news = report.sections.news;
  const tech = report.sections.technical;

  const crossAgent = Array.isArray(report.conflicting_findings) ? report.conflicting_findings : [];
  const newsConflicts =
    news?.status === "ok" && Array.isArray(news.result?.conflicts) ? news.result.conflicts : [];
  const cond = tech?.status === "ok" ? tech.result?.technical_conditions : null;
  const technicalMixed =
    cond && isNum(cond.bullish_count) && isNum(cond.bearish_count) && cond.bullish_count > 0 && cond.bearish_count > 0
      ? [`The technical rules disagree with each other: ${cond.bullish_count} bullish and ${cond.bearish_count} bearish out of 3 trend rules.`]
      : [];

  const nothing = !crossAgent.length && !newsConflicts.length && !technicalMixed.length;

  return (
    <div style={box}>
      <h5>Conflicting findings<Badge kind="Interpretation" /></h5>

      <p><strong>Between the agents</strong></p>
      {!riskOk ? (
        <p>This check could not be done because the Risk Agent was unavailable.</p>
      ) : crossAgent.length ? (
        <ul>{crossAgent.map((c, i) => <li key={i}>{c}</li>)}</ul>
      ) : (
        <p>No conflicts found between the agents' results.</p>
      )}

      <p><strong>Inside the news</strong></p>
      {news?.status !== "ok" ? (
        <p>This check could not be done because the News Agent was unavailable.</p>
      ) : newsConflicts.length ? (
        <ul>{newsConflicts.map((c, i) => <li key={i}>{c}</li>)}</ul>
      ) : (
        <p>No conflicting news reports found.</p>
      )}

      <p><strong>Inside the technical signals</strong></p>
      {tech?.status !== "ok" ? (
        <p>This check could not be done because the Technical Agent was unavailable.</p>
      ) : technicalMixed.length ? (
        <ul>{technicalMixed.map((c, i) => <li key={i}>{c}</li>)}</ul>
      ) : (
        <p>The technical rules point the same way.</p>
      )}

      <p style={{ fontSize: 11 }}>
        {nothing
          ? "No conflicts were found in the checks that could be done."
          : "A conflict means two parts of the analysis point in different directions. Neither side is wrong, so the result should be read with extra care."}
      </p>
    </div>
  );
}

// Short guide that explains the three tags used in the report
function ReportGuide() {
  return (
    <div style={box}>
      <h5>How to read this report</h5>
      <p><Badge kind="Fact" /> Taken directly from a source (Yahoo Finance or NSE India), shown with its link and the time it was retrieved.</p>
      <p><Badge kind="Calculated" /> A number worked out by this system from the facts, using a formula that is stated in the report.</p>
      <p><Badge kind="Interpretation" /> A plain-English reading written by fixed rules from the numbers. It is not investment advice.</p>
      <p style={{ fontSize: 11 }}>
        Anything that could not be found is shown as "Not available". Nothing is invented to fill a gap.
      </p>
    </div>
  );
}

// Company overview section (Module 8, feature 1)
function CompanyOverview({ overview }) {
  if (!overview) return null; // older saved reports do not have this section
  if (overview.status !== "ok") {
    return (
      <div style={box}>
        <h5>Company overview<Badge kind="Fact" /></h5>
        <p>Company overview is unavailable: {overview.reason}</p>
      </div>
    );
  }
  const p = overview.profile;
  const show = (v) => (v === null || v === undefined || v === "" ? "Not available" : String(v));
  const marketCap = p.market_cap
    ? `${Number(p.market_cap).toLocaleString("en-IN")} ${p.currency || ""}`
    : "Not available";
  const rows = [
    ["Company name", show(p.name)],
    ["Ticker", show(p.ticker)],
    ["Exchange", show(p.exchange)],
    ["Sector", show(p.sector)],
    ["Industry", show(p.industry)],
    ["Country", show(p.country)],
    ["Currency", show(p.currency)],
    ["Market capitalisation", marketCap],
    ["Website", show(p.website)],
  ];
  return (
    <div style={box}>
      <h5>Company overview<Badge kind="Fact" /></h5>
      <Table head={["Detail", "Value"]} rows={rows} />
      <p><strong>Business summary:</strong> {show(p.summary)}</p>
      <p style={{ fontSize: 11 }}>
        Source: {overview.source.name} ({overview.source.url}). Retrieved at: {overview.source.retrieved_at}
      </p>
    </div>
  );
}

export default function SupervisorReport({ output }) {
  const reportRef = useRef(null);
  const { report, log } = output;
  const sections = Object.entries(report.sections);
  const DONE = ["fundamental", "technical", "news", "risk"]; // agents that now have their own section

  function downloadPdf() {
    const win = window.open("", "_blank");
    if (!win) {
      window.alert("Please allow pop-ups for this site, then click again.");
      return;
    }
    win.document.write(
      `<html><head><title>${report.ticker} research report</title>
      <style>body{font-family:Arial;font-size:12px;color:#000;padding:20px}
      table{width:100%;border-collapse:collapse}</style></head>
      <body>${reportRef.current.innerHTML}</body></html>`
    );
    win.document.close();
    win.focus();
    win.print();
  }

  return (
    <section className="card">
      <button type="button" style={pdfButton} onClick={downloadPdf}>⬇ Download final report (PDF)</button>

      <div ref={reportRef}>
        <h4>Supervisor report: {report.ticker}</h4>
        <p><strong>Overall status: {report.overall_status}</strong></p>

        <ReportGuide />

        <CompanyOverview overview={report.company_overview} />

        <div style={box}>
          <h5>Task list</h5>
          <Table
            head={["Agent", "Status", "Attempts", "Message"]}
            rows={sections.map(([, s]) => [
              s.agent,
              s.status === "ok" ? "Completed" : "Incomplete",
              s.attempts,
              s.status === "ok" ? "Result checked" : `Could not be completed: ${s.reason}`,
            ])}
          />
        </div>

        <FundamentalSection section={report.sections.fundamental} />

        <TechnicalSection section={report.sections.technical} />

        <NewsSection section={report.sections.news} />

        <RiskSection section={report.sections.risk} />

        {sections
          .filter(([name, s]) => !DONE.includes(name) && s.status === "ok")
          .map(([name, s]) => (
            <div key={name} style={box}>
              <h5>{s.agent}</h5>
              <Table head={["Measure", "Result"]} rows={toRows(s.result)} />
            </div>
          ))}

        <ConflictsSection report={report} />

        <div style={box}>
          <h5>What the Supervisor did</h5>
          <ol>{log.map((line, i) => <li key={i}>{line}</li>)}</ol>
        </div>

        <p>{report.note}</p>
      </div>
    </section>
  );
}
