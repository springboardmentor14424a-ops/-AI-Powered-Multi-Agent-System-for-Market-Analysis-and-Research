import React, { useMemo, useState } from "react";
import "./NewsSentiment.css";

const API_URL = "http://127.0.0.1:8000";

function formatDate(value) {
  if (!value) return "Publication date unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function SentimentBadge({ value }) {
  const sentiment = ["positive", "negative", "neutral"].includes(value) ? value : "neutral";
  return <span className={`ns-badge ns-${sentiment}`}>{sentiment}</span>;
}

function NewsCard({ item, type }) {
  const title = type === "positive" ? "Most Positive News" : "Most Negative News";
  if (!item) return <article className={`ns-highlight ns-${type}`}><div className="ns-highlight-heading"><strong>{title}</strong></div><div className="ns-highlight-body"><p>No {type} news items were returned by the selected sources.</p></div></article>;
  const strength = Math.min(95, 55 + Math.abs(Number(item.sentiment?.score || 0)) * 10);
  return (
    <article className={`ns-highlight ns-${type}`}>
      <div className="ns-highlight-heading"><strong>{type === "positive" ? "● " : "● "}{title}</strong><span className="ns-strength">Keyword strength: {strength}%</span></div>
      <div className="ns-highlight-body">
        <h3>{item.title}</h3><p>{item.summary}</p>
        <div className="ns-meta"><span>{item.source || "Source unavailable"}</span><span>{formatDate(item.published_at)}</span></div>
        {item.url && <a href={item.url} target="_blank" rel="noopener noreferrer">Open original source ↗</a>}
      </div>
    </article>
  );
}

export default function NewsSentiment({ token, initialTicker = "" }) {
  const [ticker, setTicker] = useState(initialTicker);
  const [limit, setLimit] = useState(20);
  const [includeFilings, setIncludeFilings] = useState(true);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showAllNews, setShowAllNews] = useState(false);

  async function analyze(event) {
    if (event) event.preventDefault();
    const symbol = ticker.trim().toUpperCase();
    if (!symbol) { setError("Enter a stock ticker symbol."); return; }
    setLoading(true); setError(""); setShowAllNews(false);
    try {
      const query = new URLSearchParams({ limit: String(limit), include_official_filings: String(includeFilings) });
      const response = await fetch(`${API_URL}/stocks/${encodeURIComponent(symbol)}/news-sentiment?${query}`, { headers: { Authorization: `Bearer ${token}` } });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "News analysis failed.");
      setData(body);
    } catch (err) { setError(err.message || "Unable to retrieve news."); }
    finally { setLoading(false); }
  }

  const items = data?.items || [];
  const counts = data?.sentiment_summary || { positive: 0, neutral: 0, negative: 0 };
  const total = items.length;
  const positivePct = total ? counts.positive / total * 100 : 0;
  const neutralPct = total ? counts.neutral / total * 100 : 0;
  const negativePct = total ? counts.negative / total * 100 : 0;
  const prediction = useMemo(() => {
    if (!total) return { label: "No data", share: 0 };
    const rows = [["Positive", counts.positive || 0], ["Neutral", counts.neutral || 0], ["Negative", counts.negative || 0]].sort((a, b) => b[1] - a[1]);
    return { label: rows[0][0], share: rows[0][1] / total * 100 };
  }, [counts, total]);
  const consensus = !total ? "No sentiment data" : positivePct >= 60 ? "Strongly Positive" : positivePct > negativePct + 10 ? "Positive" : negativePct >= 60 ? "Strongly Negative" : negativePct > positivePct + 10 ? "Negative" : "Mixed / Neutral";
  const mostPositive = items.filter(x => x.sentiment?.label === "positive").sort((a,b) => Number(b.sentiment?.score || 0) - Number(a.sentiment?.score || 0))[0];
  const mostNegative = items.filter(x => x.sentiment?.label === "negative").sort((a,b) => Number(a.sentiment?.score || 0) - Number(b.sentiment?.score || 0))[0];
  const donutStyle = { background: `conic-gradient(#16a34a 0 ${positivePct}%, #f4b740 ${positivePct}% ${positivePct + neutralPct}%, #e11d48 ${positivePct + neutralPct}% 100%)` };

  return (
    <main className="ns-page">
      <header className="ns-topbar">
        <div className="ns-brand"><div className="ns-brand-icon">↗</div><div><h1>Stock Sentiment Analysis</h1><p>Real-time financial news and market sentiment dashboard</p></div></div>
        <form className="ns-search" onSubmit={analyze}><input value={ticker} onChange={e => setTicker(e.target.value.toUpperCase())} placeholder="Search ticker (e.g. AMZN)" aria-label="Stock ticker"/><button type="submit" disabled={loading}>{loading ? "Searching..." : "Search"}</button></form>
      </header>

      <section className="ns-stockbar">
        <div className="ns-symbol">{(data?.ticker || ticker || "STOCK").toUpperCase()}</div>
        <div className="ns-market-info"><strong>{data?.ticker || ticker || "Selected stock"}</strong><span>GLOBAL MARKET</span><span>{data?.generated_at ? formatDate(data.generated_at) : "Run an analysis to load data"}</span></div>
        <div className="ns-stock-actions">
          <select aria-label="Maximum news items" value={limit} onChange={e => setLimit(Number(e.target.value))}><option value={10}>10 items</option><option value={20}>20 items</option><option value={30}>30 items</option><option value={50}>50 items</option></select>
          <label className="ns-filings-toggle"><input type="checkbox" checked={includeFilings} onChange={e => setIncludeFilings(e.target.checked)}/> SEC filings</label>
          <button className="ns-refresh" onClick={() => analyze()} disabled={loading}>↻ Refresh</button>
        </div>
      </section>

      {error && <div className="ns-error">{error}</div>}
      {loading && <div className="ns-loading">Retrieving financial news and analyzing sentiment...</div>}
      {!data && !loading && <div className="ns-empty-state">Enter a stock ticker above and select <strong>Search</strong> to view its sentiment dashboard.</div>}

      {data && <>
        <section className="ns-overview-grid">
          <article className="ns-panel">
            <div className="ns-panel-title"><h2>Sentiment Distribution</h2><span>✣</span></div>
            <div className="ns-consensus">● &nbsp;Consensus: {consensus}</div>
            <div className="ns-percentages"><div className="positive-text"><strong>{positivePct.toFixed(1)}%</strong><span>Positive</span></div><div className="neutral-text"><strong>{neutralPct.toFixed(1)}%</strong><span>Neutral</span></div><div className="negative-text"><strong>{negativePct.toFixed(1)}%</strong><span>Negative</span></div></div>
            <div className="ns-total-note">Based on {total} retrieved news and filing items</div>
          </article>
          <article className="ns-panel ns-prediction">
            <div className="ns-panel-title"><h2>Most Represented Sentiment</h2><span>ⓘ</span></div>
            <div className={`ns-prediction-pill ns-${prediction.label.toLowerCase()}`}>● &nbsp;{prediction.label}</div>
            <div className="ns-progress"><span style={{width: `${prediction.share}%`}}/></div>
            <p>{prediction.share.toFixed(1)}% of retrieved items</p><small>This is the share of articles in the largest sentiment group, not prediction accuracy.</small>
          </article>
          <article className="ns-panel ns-classification">
            <div className="ns-panel-title"><h2>Sentiment Classification</h2><span>◉</span></div>
            <p className="ns-chart-caption">Sentiment breakdown for {data.ticker}</p>
            <div className="ns-chart-layout"><div className="ns-donut" style={donutStyle}><div className="ns-donut-hole"><strong>{total}</strong><span>items</span></div></div><div className="ns-legend"><span><i className="dot positive-dot"/>Positive</span><span><i className="dot neutral-dot"/>Neutral</span><span><i className="dot negative-dot"/>Negative</span></div></div>
          </article>
        </section>

        <section className="ns-highlights-grid"><NewsCard item={mostPositive} type="positive"/><NewsCard item={mostNegative} type="negative"/></section>

        <section className="ns-lower-grid">
          <article className="ns-panel"><h2>Important Corporate Events</h2>{Object.keys(data.event_summary || {}).length ? <div className="ns-event-list">{Object.entries(data.event_summary).map(([event,count]) => <span key={event}>{event.replaceAll("_", " ")} <b>{count}</b></span>)}</div> : <p>No event categories detected.</p>}</article>
          <article className="ns-panel"><h2>Conflicting / Uncertain Reports</h2>{data.conflicting_reports?.length ? data.conflicting_reports.map((conflict,index) => <div className="ns-conflict" key={index}><strong>{conflict.topic}</strong><p>{conflict.message}</p>{conflict.reports?.map((report,i) => <p key={i}><a href={report.url} target="_blank" rel="noopener noreferrer">{report.source}: {report.title}</a> — {report.sentiment}</p>)}</div>) : <p>No direct opposite-sentiment headline conflict detected. This does not prove that all reports agree.</p>}</article>
        </section>

        <section className="ns-panel ns-all-news"><div className="ns-all-news-heading"><div><h2>Recent News &amp; Official Announcements</h2><p>Source links, publication dates, event labels and automated sentiment.</p></div><button onClick={() => setShowAllNews(v => !v)}>{showAllNews ? "Hide news" : `View all ${total} items`}</button></div>
          {showAllNews && <div className="ns-news-list">{items.map((item,index) => <article className="ns-news-item" key={`${item.url || item.title}-${index}`}><div className="ns-news-heading"><SentimentBadge value={item.sentiment?.label}/><span>{item.source_type === "official_company_filing" ? "Official filing" : "Financial news"}</span></div><h3>{item.title}</h3><p>{item.summary}</p><div className="ns-meta"><span>{item.source}</span><span>{formatDate(item.published_at)}</span></div><div className="ns-tags">{(item.event_types || []).map(event => <span key={event}>{event.replaceAll("_", " ")}</span>)}</div><small>{item.uncertainty_note}</small>{item.url && <a href={item.url} target="_blank" rel="noopener noreferrer">Open original source ↗</a>}</article>)}</div>}
        </section>
        <footer className="ns-disclaimer">{data.disclaimer}<br/>Sentiment is generated using keyword matching and can miss context, negation or nuance. Verify material information using the original sources.</footer>
      </>}
    </main>
  );
}
