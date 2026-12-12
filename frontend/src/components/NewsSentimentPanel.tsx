import React, { useMemo, useState } from "react";
import { IconAlertTriangle, IconCheck, IconCpu } from "./Icons";
import type { NewsSentimentAnalysis } from "../types";

interface NewsSentimentPanelProps {
  analysis: NewsSentimentAnalysis | null;
  loading?: boolean;
  error?: string | null;
}

export function NewsSentimentPanel({
  analysis,
  loading = false,
  error = null,
}: NewsSentimentPanelProps) {
  const [activeTab, setActiveTab] = useState<"events" | "articles" | "conflicts">("events");
  const [sentimentFilter, setSentimentFilter] = useState<"all" | "positive" | "neutral" | "negative">("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");

  const filteredArticles = useMemo(() => {
    if (!analysis) return [];
    return analysis.articles.filter((a) => {
      if (sentimentFilter !== "all" && a.sentiment !== sentimentFilter) return false;
      if (categoryFilter === "official" && !a.is_official) return false;
      if (categoryFilter !== "all" && categoryFilter !== "official" && a.category !== categoryFilter) {
        return false;
      }
      return true;
    });
  }, [analysis, sentimentFilter, categoryFilter]);

  if (loading) {
    return (
      <section className="fundamental-trends-card loading-state" aria-label="News & Sentiment Analysis">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">News, Corporate Announcements &amp; Sentiment Agent</h3>
            <span className="section-badge-engine">Python Sentiment Agent</span>
          </div>
        </div>
        <p className="loading-text">
          Retrieving recent financial news, official announcements, corporate events, and sentiment signals…
        </p>
      </section>
    );
  }

  if (error && !analysis) {
    return (
      <section className="fundamental-trends-card empty" aria-label="News & Sentiment Analysis">
        <div className="section-header-row">
          <div className="section-title-wrap">
            <h3 className="section-title">News, Corporate Announcements &amp; Sentiment Agent</h3>
            <span className="section-badge-engine">Python Sentiment Agent</span>
          </div>
        </div>
        <p className="empty-notice">{error}</p>
      </section>
    );
  }

  if (!analysis) return null;

  const sentClass =
    analysis.label === "Positive"
      ? "trend-up"
      : analysis.label === "Negative"
      ? "trend-down"
      : "trend-mixed";

  const { counts, event_counts, corporate_events, conflicts_and_uncertainties } = analysis;

  return (
    <section className="fundamental-trends-card news-sentiment-card" aria-label="News & Sentiment Analysis">
      <div className="section-header-row">
        <div className="section-title-wrap">
          <h3 className="section-title">
            News, Corporate Announcements &amp; Sentiment{" "}
            <span className="title-muted">
              ({analysis.date_range.start} to {analysis.date_range.end})
            </span>
          </h3>
          <div className="engine-verified-pill">
            <IconCpu size={14} className="engine-icon" />
            <span>Sentiment Agent · {analysis.scoring_method}</span>
          </div>
        </div>

        <div className={`technical-trend-pill ${sentClass}`}>
          <span>{analysis.label} Sentiment</span>
          <span className="trend-score-chip">
            Score {analysis.score >= 0 ? "+" : ""}
            {analysis.score.toFixed(2)}
          </span>
        </div>
      </div>

      {/* Sentiment Breakdown & Corporate Event Counts */}
      <div className="technical-metrics-grid">
        <div className="tech-metric-card">
          <span className="tech-metric-label">Coverage Breakdown</span>
          <strong className="tech-metric-value">{counts.total} Articles</strong>
          <span className="tech-metric-sub">
            <span className="val-pos">{counts.positive} Positive</span> · {counts.neutral} Neutral ·{" "}
            <span className="val-neg">{counts.negative} Negative</span>
          </span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">Official Announcements</span>
          <strong className="tech-metric-value">{event_counts.official_announcements}</strong>
          <span className="tech-metric-sub">SEC filings &amp; official press releases</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">Earnings &amp; Guidance</span>
          <strong className="tech-metric-value">{event_counts.earnings}</strong>
          <span className="tech-metric-sub">Quarterly results &amp; outlook updates</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">Acquisitions &amp; Deals</span>
          <strong className="tech-metric-value">{event_counts.acquisition}</strong>
          <span className="tech-metric-sub">M&amp;A, stakes &amp; strategic transactions</span>
        </div>

        <div className="tech-metric-card">
          <span className="tech-metric-label">Regulatory &amp; Legal</span>
          <strong className="tech-metric-value">{event_counts.regulatory}</strong>
          <span className="tech-metric-sub">Filings, approvals, probes &amp; rulings</span>
        </div>
      </div>

      {analysis.warnings.length > 0 && (
        <div className="technical-warnings-list">
          {analysis.warnings.map((w, idx) => (
            <div key={idx} className="technical-warning-item">
              <IconAlertTriangle size={14} />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {/* Sub-Tabs: Corporate Events | All Articles | Conflicts & Uncertainty */}
      <div className="trends-card-header">
        <div className="trends-tab-buttons">
          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "events" ? "active" : ""}`}
            onClick={() => setActiveTab("events")}
          >
            Corporate Events &amp; Announcements ({corporate_events.length})
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "articles" ? "active" : ""}`}
            onClick={() => setActiveTab("articles")}
          >
            All News &amp; Sources ({counts.total})
          </button>

          <button
            type="button"
            className={`trends-subtab-btn ${activeTab === "conflicts" ? "active" : ""}`}
            onClick={() => setActiveTab("conflicts")}
          >
            Conflicts &amp; Uncertainty ({conflicts_and_uncertainties.length})
          </button>
        </div>
      </div>

      {/* Tab 1: Summarized Corporate Events & Investor Impact */}
      {activeTab === "events" && (
        <div className="trends-content-panel">
          {corporate_events.length === 0 ? (
            <p className="empty-subtext">
              No major earnings, acquisition, regulatory, or official announcements detected in this window.
            </p>
          ) : (
            <div className="news-events-grid">
              {corporate_events.map((ev, idx) => (
                <div key={`${ev.date}-${idx}`} className={`news-event-card sentiment-${ev.sentiment}`}>
                  <div className="condition-card-top">
                    <div className="news-tag-group">
                      <span className="condition-indicator-tag">{ev.category_label}</span>
                      {ev.is_official && <span className="official-badge">Official</span>}
                    </div>
                    <span
                      className={`condition-status-badge ${
                        ev.sentiment === "positive"
                          ? "status-bullish"
                          : ev.sentiment === "negative"
                          ? "status-bearish"
                          : "status-neutral"
                      }`}
                    >
                      {ev.sentiment.toUpperCase()} ({ev.score >= 0 ? "+" : ""}
                      {ev.score.toFixed(2)})
                    </span>
                  </div>

                  <div className="condition-name">{ev.title}</div>
                  {ev.summary && ev.summary !== ev.title && (
                    <p className="condition-summary">{ev.summary}</p>
                  )}

                  <div className="investor-impact-box">
                    <strong>Why it matters to investors:</strong> {ev.investor_impact}
                  </div>

                  <div className="news-meta-footer">
                    <span>
                      {ev.publisher} · {ev.date}
                    </span>
                    {ev.url && (
                      <a
                        href={ev.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="news-source-link"
                      >
                        Source Link ↗
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Full Article Feed with Source Links & Dates */}
      {activeTab === "articles" && (
        <div className="trends-content-panel">
          <div className="news-filter-bar">
            <div className="news-filter-pills">
              {(["all", "positive", "neutral", "negative"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  className={`trends-subtab-btn ${sentimentFilter === s ? "active" : ""}`}
                  onClick={() => setSentimentFilter(s)}
                >
                  {s === "all" ? "All Sentiment" : s.charAt(0).toUpperCase() + s.slice(1)}
                </button>
              ))}
            </div>
            <select
              className="news-category-select"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter by corporate event category"
            >
              <option value="all">All Event Types</option>
              <option value="official">Official Announcements Only</option>
              <option value="earnings">Earnings &amp; Guidance</option>
              <option value="acquisition">Acquisitions &amp; M&amp;A</option>
              <option value="regulatory">Regulatory &amp; Legal</option>
              <option value="leadership_ops">Leadership &amp; Operations</option>
              <option value="market_commentary">Market Commentary</option>
            </select>
          </div>

          {filteredArticles.length === 0 ? (
            <p className="empty-subtext">No articles match the selected filters.</p>
          ) : (
            <ul className="news-article-list">
              {filteredArticles.map((art, idx) => (
                <li key={`${art.date}-${idx}`} className="news-article-row">
                  <div className="news-article-main">
                    <div className="news-article-badges">
                      <span className="news-date-chip">{art.date}</span>
                      <span className="news-publisher-chip">{art.publisher}</span>
                      <span className="news-cat-chip">{art.category_label}</span>
                      {art.is_official && <span className="official-badge">Official</span>}
                      {art.uncertain && <span className="uncertain-badge">Uncertain / Unconfirmed</span>}
                    </div>
                    <div className="news-article-title">{art.title}</div>
                    {art.summary && art.summary !== art.title && (
                      <p className="news-article-summary">{art.summary}</p>
                    )}
                  </div>

                  <div className="news-article-side">
                    <span
                      className={`condition-status-badge ${
                        art.sentiment === "positive"
                          ? "status-bullish"
                          : art.sentiment === "negative"
                          ? "status-bearish"
                          : "status-neutral"
                      }`}
                    >
                      {art.sentiment.toUpperCase()} ({art.score >= 0 ? "+" : ""}
                      {art.score.toFixed(2)})
                    </span>
                    {art.url ? (
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="news-source-link"
                      >
                        Read Source ↗
                      </a>
                    ) : (
                      <span className="news-no-link">Offline archive</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Tab 3: Conflicting Reports & Uncertain Information */}
      {activeTab === "conflicts" && (
        <div className="trends-content-panel">
          {conflicts_and_uncertainties.length === 0 ? (
            <div className="audit-clean-state">
              <IconCheck size={20} className="clean-check-icon" />
              <div>
                <strong>No Major Conflicts or Speculative Flags Detected</strong>
                <p className="clean-text">
                  Headlines in this window showed consistent directional tone without speculative markers.
                </p>
              </div>
            </div>
          ) : (
            <div className="audit-inconsistencies-list">
              {conflicts_and_uncertainties.map((item, idx) => (
                <div key={`${item.type}-${idx}`} className={`audit-warning-box severity-${item.severity}`}>
                  <div className="audit-box-header">
                    <IconAlertTriangle size={18} className="audit-icon" />
                    <span className="audit-title">{item.title}</span>
                    <span className="audit-severity-pill">{item.severity}</span>
                  </div>
                  <p className="audit-explanation">{item.detail}</p>
                  {item.examples?.length > 0 && (
                    <ul className="conflict-examples-list">
                      {item.examples.map((ex, i) => (
                        <li key={i}>{ex}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="data-notes-box">
        <span className="data-notes-title">Sources: {analysis.sources.join(" · ")}</span>
      </div>

      <div className="technical-disclaimer-bar">
        <IconAlertTriangle size={15} />
        <span>{analysis.disclaimer}</span>
      </div>
    </section>
  );
}
