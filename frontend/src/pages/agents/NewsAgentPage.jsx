import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useResearch } from "../../context/ResearchContext";

const PLAYFAIR_STYLE = { fontFamily: '"Playfair Display", Georgia, serif' };
const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function normalizeSentimentLabel(raw) {
  const s = String(raw || "").trim();
  if (!s) return "Neutral";
  const lower = s.toLowerCase();
  if (lower.includes("bull") || lower.includes("pos")) return "Bullish / Positive";
  if (lower.includes("bear") || lower.includes("neg")) return "Bearish / Negative";
  return s;
}

function sentimentBadgeClass(label) {
  const l = String(label || "").toLowerCase();
  if (l.includes("bull") || l.includes("pos")) {
    return "bg-emerald-950/60 text-emerald-300 border-emerald-500/40";
  }
  if (l.includes("bear") || l.includes("neg")) {
    return "bg-rose-950/60 text-rose-300 border-rose-500/40";
  }
  return "bg-[#121432] text-[#F5D793] border-[#E6C27A]/35";
}

function formatDateLabel(val) {
  if (!val) return "Recent";
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return String(val).slice(0, 16);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function classifyAnnouncementType(article = {}) {
  const explicit = String(
    article?.event_type || article?.announcement_type || article?.category || ""
  )
    .trim()
    .toUpperCase();

  if (explicit.includes("EARN") || explicit.includes("QUARTER") || explicit.includes("RESULT")) {
    return "Earnings";
  }
  if (explicit.includes("ACQ") || explicit.includes("MERGER") || explicit.includes("M&A")) {
    return "Acquisition";
  }
  if (explicit.includes("REG") || explicit.includes("SEBI") || explicit.includes("SEC")) {
    return "Regulatory";
  }
  if (explicit.includes("MGMT") || explicit.includes("CEO") || explicit.includes("BOARD")) {
    return "Management";
  }

  const text = `${article?.title || article?.headline || ""} ${
    article?.summary || article?.snippet || article?.description || ""
  }`.toLowerCase();

  if (/\b(earnings|quarterly|q[1-4]\b|fy\d{2,4}|revenue|net profit|eps|guidance)\b/.test(text)) {
    return "Earnings";
  }
  if (/\b(acqui\w*|merger|m&a|stake|takeover|buyout|deal)\b/.test(text)) {
    return "Acquisition";
  }
  if (/\b(regulator\w*|sebi|sec|fda|compliance|approval|filing|probe|fine)\b/.test(text)) {
    return "Regulatory";
  }
  if (/\b(ceo|cfo|md|board|appoint\w*|resign\w*|leadership|management)\b/.test(text)) {
    return "Management";
  }
  return "General";
}

function buildInvestorRelevance(article = {}, eventType = "General") {
  const explicit =
    article?.investor_impact || article?.impact || article?.why_it_matters || article?.relevance;
  if (explicit) return String(explicit);

  if (eventType === "Acquisition") {
    return "May expand market reach, product lines, or cost synergies—watch deal valuation, integration risk, and financing terms.";
  }
  if (eventType === "Earnings") {
    return "Directly tests revenue momentum, margin durability, and management guidance against market expectations.";
  }
  if (eventType === "Regulatory") {
    return "Can alter compliance costs, approval timelines, or operating boundaries depending on final agency action.";
  }
  if (eventType === "Management") {
    return "Leadership transitions can influence strategic priorities, capital allocation, and execution pace.";
  }
  return "Contextual headline—verify primary company filings or exchange disclosures before treating as a standalone catalyst.";
}

function extractConflicts(newsDetails = {}, articles = []) {
  const list = Array.isArray(newsDetails?.conflicts)
    ? newsDetails.conflicts
    : Array.isArray(newsDetails?.conflicting_reports)
      ? newsDetails.conflicting_reports
      : [];

  if (list.length > 0) {
    return list.map((item, idx) =>
      typeof item === "string"
        ? {
            id: idx,
            headline: item,
            likely: "Conditional / Unconfirmed",
            unlikely: "Disputed across sources",
          }
        : {
            id: idx,
            headline:
              item?.statement || item?.summary || item?.headline || "Conflicting coverage noted.",
            likely: item?.likely || item?.likely_outcome || "Partially supported in coverage",
            unlikely: item?.unlikely || item?.unlikely_outcome || "Unverified / contested",
          }
    );
  }

  const flagged = articles.filter((a) => {
    const text = `${a?.title || a?.headline || ""} ${a?.summary || a?.snippet || ""}`;
    return (
      Boolean(a?.conflicting) ||
      Boolean(a?.is_conflict) ||
      /\b(conflicting|disputed|rumor|unconfirmed|denied|contradict\w*)\b/i.test(text)
    );
  });

  if (flagged.length > 0) {
    return flagged.slice(0, 3).map((a, idx) => ({
      id: idx,
      headline: a?.title || a?.headline || "Conflicting report detected",
      likely: a?.likely_outcome || "Pending official company/exchange confirmation",
      unlikely: a?.unlikely_outcome || "100% certainty before filing verification",
    }));
  }

  const hasBull = articles.some((a) => {
    const s = String(a?.sentiment || a?.label || "").toLowerCase();
    return s.includes("pos") || s.includes("bull");
  });
  const hasBear = articles.some((a) => {
    const s = String(a?.sentiment || a?.label || "").toLowerCase();
    return s.includes("neg") || s.includes("bear");
  });

  if (hasBull && hasBear && articles.length >= 2) {
    return [
      {
        id: 0,
        headline: "Mixed sentiment signals across recent items (both bullish and bearish coverage).",
        likely: "Near-term price sensitivity to upcoming disclosures or catalysts",
        unlikely: "Uniform market consensus in a single direction",
      },
    ];
  }

  return [];
}

export default function NewsAgentPage() {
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

  const [sentimentFilter, setSentimentFilter] = useState("ALL"); // ALL | POSITIVE | NEUTRAL | NEGATIVE
  const [eventFilter, setEventFilter] = useState("ALL"); // ALL | Earnings | Acquisition | Regulatory | Management | General
  const [queryFilter, setQueryFilter] = useState("");
  const [liveNewsFallback, setLiveNewsFallback] = useState(null);

  useEffect(() => {
    loadTasksHistory?.();
  }, [loadTasksHistory]);

  useEffect(() => {
    const urlTaskId = searchParams.get("taskId");
    if (urlTaskId && urlTaskId !== String(activeTaskId || "")) {
      selectTask?.(urlTaskId);
    }
  }, [searchParams, activeTaskId, selectTask]);

  useEffect(() => {
    setLiveNewsFallback(null);
  }, [activeTaskId, selectedTicker, selectedMarket]);

  const reportObj = useMemo(() => {
    if (!activeReport) return null;
    return activeReport.report || activeReport;
  }, [activeReport]);

  const companyName = reportObj?.company_name || selectedTicker || "Target Stock";
  const symbol = reportObj?.symbol || selectedTicker || "—";
  const market = reportObj?.market || selectedMarket || "NSE";

  useEffect(() => {
    const existingArticles =
      reportObj?.news_details?.articles || reportObj?.news?.articles || [];
    if (!symbol || symbol === "—" || existingArticles.length > 0) return;

    let cancelled = false;
    const params = new URLSearchParams({ market });
    if (companyName && companyName !== "Target Stock") {
      params.set("company_name", companyName);
    }

    fetch(`${API_BASE}/api/agents/news/${encodeURIComponent(symbol)}?${params.toString()}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data && Array.isArray(data.articles)) {
          setLiveNewsFallback(data);
        }
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [reportObj, symbol, market, companyName]);

  const newsDetails = useMemo(() => {
    if (Array.isArray(reportObj?.news_details?.articles) && reportObj.news_details.articles.length > 0) {
      return reportObj.news_details;
    }
    if (Array.isArray(reportObj?.news?.articles) && reportObj.news.articles.length > 0) {
      return reportObj.news;
    }
    return liveNewsFallback || reportObj?.news_details || reportObj?.news || {};
  }, [reportObj, liveNewsFallback]);

  const rawArticles = useMemo(() => {
    const list =
      newsDetails.articles ||
      newsDetails.headlines ||
      newsDetails.announcements ||
      newsDetails.items ||
      reportObj?.news_articles ||
      [];
    return Array.isArray(list) ? list : [];
  }, [newsDetails, reportObj]);

  const enrichedArticles = useMemo(() => {
    return rawArticles.map((art, idx) => {
      const eventType = classifyAnnouncementType(art);
      const sentLabel = normalizeSentimentLabel(art?.sentiment || art?.label || "Neutral");
      const rawConf = Number(art?.confidence ?? NaN);
      const confidencePct = Number.isFinite(rawConf)
        ? rawConf <= 1
          ? Math.round(rawConf * 100)
          : Math.round(rawConf)
        : null;
      return {
        ...art,
        _idx: idx,
        _eventType: eventType,
        _sentLabel: sentLabel,
        _confidencePct: confidencePct,
        _investorNote: buildInvestorRelevance(art, eventType),
      };
    });
  }, [rawArticles]);

  const conflicts = useMemo(
    () => extractConflicts(newsDetails, enrichedArticles),
    [newsDetails, enrichedArticles]
  );

  const overallSentiment = normalizeSentimentLabel(
    newsDetails.overall_sentiment || newsDetails.sentiment || "Neutral"
  );

  const sentimentScore = useMemo(() => {
    const v = Number(
      newsDetails.sentiment_score ?? newsDetails.score ?? newsDetails.polarity ?? NaN
    );
    return Number.isFinite(v) ? v : null;
  }, [newsDetails]);

  const mlStats = useMemo(() => {
    const ml = newsDetails.ml_training || newsDetails.ml_model || newsDetails.model_meta || {};
    return {
      status:
        ml.status ||
        newsDetails.training_status ||
        "Normalized & Pre-processed Dataset • Classifier Active",
      modelName: ml.model_name || newsDetails.model_name || "Sentiment & Announcement ML",
      samples: ml.dataset_size ?? ml.samples ?? newsDetails.processed_count ?? rawArticles.length,
    };
  }, [newsDetails, rawArticles.length]);

  const themes = useMemo(() => {
    const list = newsDetails.key_themes || newsDetails.themes || newsDetails.topics || [];
    return Array.isArray(list) ? list : [];
  }, [newsDetails]);

  const summaryText =
    newsDetails.summary ||
    newsDetails.overview ||
    reportObj?.cio_synthesis?.news_summary ||
    "";

  const filteredArticles = useMemo(() => {
    return enrichedArticles.filter((art) => {
      const artSent = String(
        art?.sentiment || art?.label || art?.polarity || "neutral"
      ).toLowerCase();

      if (sentimentFilter === "POSITIVE") {
        if (!artSent.includes("pos") && !artSent.includes("bull")) return false;
      } else if (sentimentFilter === "NEGATIVE") {
        if (!artSent.includes("neg") && !artSent.includes("bear")) return false;
      } else if (sentimentFilter === "NEUTRAL") {
        if (
          artSent.includes("pos") ||
          artSent.includes("bull") ||
          artSent.includes("neg") ||
          artSent.includes("bear")
        ) {
          return false;
        }
      }

      if (eventFilter !== "ALL" && art._eventType !== eventFilter) {
        return false;
      }

      if (queryFilter.trim()) {
        const q = queryFilter.trim().toLowerCase();
        const hay = `${art?.title || art?.headline || ""} ${art?.source || ""} ${
          art?.summary || art?.snippet || ""
        } ${art._eventType} ${art._investorNote}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }

      return true;
    });
  }, [enrichedArticles, sentimentFilter, eventFilter, queryFilter]);

  const taskOptions = Array.isArray(tasksHistory) ? tasksHistory : [];

  return (
    <div style={PLAYFAIR_STYLE} className="space-y-6 text-[#E0E1EE]">
      {/* Header & Task Switcher */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="text-[11px] uppercase tracking-wider text-[#E6C27A]">
            Agent Workspace • Market Headlines & Sentiment
          </span>
          <h1
            style={PLAYFAIR_STYLE}
            className="text-2xl md:text-3xl font-semibold text-[#F5D793] mt-0.5"
          >
            News & Sentiment Agent
          </h1>
          <p className="text-sm text-[#E0E1EE]/70 mt-1">
            {companyName} <span className="font-mono text-[#E6C27A]">({symbol})</span> • {market}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {taskOptions.length > 0 && (
            <div className="flex items-center gap-2">
              <label htmlFor="news-task-select" className="text-xs text-[#E0E1EE]/70">
                Task:
              </label>
              <select
                id="news-task-select"
                value={activeTaskId || ""}
                onChange={(e) => {
                  const nextId = e.target.value;
                  if (nextId) {
                    selectTask?.(nextId);
                    navigate(`/agents/news?taskId=${encodeURIComponent(nextId)}`, {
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

      {/* Conflicting / Uncertain Reports Alert Banner (Never Blank or False Certainty) */}
      {conflicts.length > 0 && (
        <div className="p-4 rounded-2xl bg-[#121432] border border-amber-400/45 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-mono font-semibold uppercase tracking-wider text-amber-300">
              ⚠ Conflicting / Uncertain Coverage Alert
            </span>
            <span className="text-[11px] font-mono text-[#E0E1EE]/65">
              Probabilistic guidance only • Not 100% certain
            </span>
          </div>
          <p className="text-xs text-[#E0E1EE]/80 leading-relaxed">
            Acquisitions, earnings revisions, regulatory reviews, or leadership shifts can carry
            competing claims. Review what available coverage treats as likely versus unlikely or
            unverified.
          </p>
          <div className="space-y-2">
            {conflicts.map((c) => (
              <div
                key={c.id}
                className="p-3 rounded-xl bg-[#06071A] border border-[#1E224A] text-xs space-y-1"
              >
                <div className="font-semibold text-[#F5D793]">{c.headline}</div>
                <div className="flex flex-wrap gap-4 text-[11px] font-mono text-[#E0E1EE]/75">
                  <span>Likely: {c.likely}</span>
                  <span>Unlikely / Disputed: {c.unlikely}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {!reportObj && !liveNewsFallback ? (
        <div className="p-6 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-3">
          <h2 style={PLAYFAIR_STYLE} className="text-lg font-semibold text-[#F5D793]">
            No News & Sentiment Report Loaded Yet
          </h2>
          <p className="text-xs text-[#E0E1EE]/70">
            Run a research task from Stock Research or pick a task from the selector above. Safe
            fallback state is active so no blank screen is shown.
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
          {/* KPI Strip */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1">
              <span className="text-xs text-[#E0E1EE]/60">Overall News Sentiment</span>
              <div
                style={PLAYFAIR_STYLE}
                className="text-xl font-semibold text-[#F5D793]"
              >
                {overallSentiment}
              </div>
              <span className="text-[11px] font-mono text-[#E0E1EE]/60">
                {sentimentScore != null
                  ? `Polarity Score: ${sentimentScore >= 0 ? "+" : ""}${sentimentScore.toFixed(2)}`
                  : "Headline tone synthesis"}
              </span>
            </div>

            <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1">
              <span className="text-xs text-[#E0E1EE]/60">Headlines & Filings Indexed</span>
              <div className="font-mono text-2xl font-semibold text-[#F5D793]">
                {rawArticles.length}
              </div>
              <span className="text-[11px] text-[#E0E1EE]/60">
                Showing {filteredArticles.length} matching filter
              </span>
            </div>

            <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1.5">
              <span className="text-xs text-[#E0E1EE]/60">Key Narratives</span>
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                {themes.length > 0 ? (
                  themes.slice(0, 4).map((th, i) => (
                    <span
                      key={i}
                      className="px-2.5 py-0.5 rounded-full bg-[#06071A] border border-[#E6C27A]/30 text-[11px] text-[#F5D793]"
                    >
                      {typeof th === "string" ? th : th?.name || th?.theme || "Theme"}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-[#E0E1EE]/50">No specific themes flagged</span>
                )}
              </div>
            </div>

            <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-1">
              <span className="text-xs text-[#E0E1EE]/60">ML Data & Model Status</span>
              <div className="text-sm font-semibold text-[#F5D793] truncate">
                {mlStats.modelName}
              </div>
              <span className="text-[11px] font-mono text-[#E0E1EE]/65 block truncate">
                {mlStats.status} ({mlStats.samples} items)
              </span>
            </div>
          </div>

          {/* Sentiment Commentary */}
          {summaryText && (
            <div className="p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-2">
              <h2 style={PLAYFAIR_STYLE} className="text-lg font-semibold text-[#F5D793]">
                Sentiment & Corporate Announcement Synthesis
              </h2>
              <p className="text-sm leading-relaxed text-[#E0E1EE]/85 whitespace-pre-line">
                {summaryText}
              </p>
            </div>
          )}

          {/* Filter Bar & Coverage Feed */}
          <div className="p-5 rounded-2xl bg-[#0E1029] border border-[#1E224A] space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 style={PLAYFAIR_STYLE} className="text-lg font-semibold text-[#F5D793]">
                Recent News, Announcements & Coverage
              </h2>

              <div className="flex flex-wrap items-center gap-2">
                {[
                  { id: "ALL", label: "All" },
                  { id: "POSITIVE", label: "Bullish" },
                  { id: "NEUTRAL", label: "Neutral" },
                  { id: "NEGATIVE", label: "Bearish" },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setSentimentFilter(tab.id)}
                    className={`px-3 py-1 rounded-lg text-xs border transition ${
                      sentimentFilter === tab.id
                        ? "bg-[#E6C27A] text-[#06071A] border-[#E6C27A] font-semibold"
                        : "bg-[#06071A] text-[#E0E1EE]/75 border-[#242958] hover:border-[#E6C27A]/40"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}

                <input
                  type="text"
                  value={queryFilter}
                  onChange={(e) => setQueryFilter(e.target.value)}
                  placeholder="Filter headlines..."
                  className="px-3 py-1 rounded-lg bg-[#06071A] border border-[#242958] text-xs text-[#E0E1EE] focus:outline-none focus:border-[#E6C27A]"
                />
              </div>
            </div>

            {/* Event / Announcement Category Filter */}
            <div className="flex flex-wrap items-center gap-1.5">
              {["ALL", "Earnings", "Acquisition", "Regulatory", "Management", "General"].map(
                (cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setEventFilter(cat)}
                    className={`px-2.5 py-1 rounded-full text-[11px] font-mono border transition ${
                      eventFilter === cat
                        ? "bg-[#1A1E47] text-[#F5D793] border-[#E6C27A]"
                        : "bg-[#06071A] text-[#E0E1EE]/65 border-[#1E224A] hover:border-[#E6C27A]/35"
                    }`}
                  >
                    {cat === "ALL" ? "All Events" : cat}
                  </button>
                )
              )}
            </div>

            {filteredArticles.length === 0 ? (
              <div className="p-6 rounded-xl bg-[#06071A] border border-[#1E224A] text-center text-xs text-[#E0E1EE]/60">
                No news or announcement items match the current filter for this research task.
              </div>
            ) : (
              <div className="space-y-3">
                {filteredArticles.map((art, idx) => {
                  const title =
                    art?.title || art?.headline || `Headline #${idx + 1}`;
                  const source = art?.source || art?.publisher || "Market Wire";
                  const pubDate = formatDateLabel(
                    art?.published_at || art?.published || art?.date
                  );
                  const sentLabel = art._sentLabel;
                  const snippet =
                    art?.summary || art?.snippet || art?.description || "";
                  const url = art?.url || art?.link || "";

                  return (
                    <article
                      key={idx}
                      className="p-4 rounded-xl bg-[#06071A] border border-[#1E224A] hover:border-[#E6C27A]/35 transition space-y-2"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="space-y-1 max-w-3xl">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="inline-block px-2 py-0.5 rounded bg-[#121432] border border-[#242958] font-mono text-[10px] text-[#E6C27A]">
                              {art._eventType}
                            </span>
                            {art._confidencePct != null && (
                              <span className="inline-block px-2 py-0.5 rounded bg-[#0E1029] border border-[#1E224A] font-mono text-[10px] text-[#E0E1EE]/65">
                                {art._confidencePct}% conf
                              </span>
                            )}
                            {art?.conflicting && (
                              <span className="inline-block px-2 py-0.5 rounded bg-amber-950/60 border border-amber-400/40 font-mono text-[10px] text-amber-300">
                                Disputed
                              </span>
                            )}
                          </div>
                          <h3 className="text-sm font-semibold text-white leading-snug">
                            {url ? (
                              <a
                                href={url}
                                target="_blank"
                                rel="noreferrer"
                                className="hover:text-[#F5D793] underline-offset-2 hover:underline"
                              >
                                {title}
                              </a>
                            ) : (
                              title
                            )}
                          </h3>
                        </div>
                        <span
                          className={`px-2.5 py-0.5 rounded-full text-[11px] font-mono border ${sentimentBadgeClass(
                            sentLabel
                          )}`}
                        >
                          {sentLabel}
                        </span>
                      </div>

                      {snippet && (
                        <p className="text-xs text-[#E0E1EE]/75 leading-relaxed">
                          {snippet}
                        </p>
                      )}

                      <p className="text-[11px] text-[#E0E1EE]/70 leading-relaxed bg-[#0E1029]/70 px-3 py-1.5 rounded-lg border border-[#1E224A]">
                        <strong className="text-[#F5D793]">Why it matters:</strong>{" "}
                        {art._investorNote}
                      </p>

                      <div className="flex items-center justify-between text-[11px] font-mono text-[#E0E1EE]/50 pt-1">
                        <span>{source}</span>
                        <span>{pubDate}</span>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}