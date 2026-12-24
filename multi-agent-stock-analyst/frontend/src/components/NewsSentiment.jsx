import React, { useState } from "react";
import axios from "axios";

const FILTERS = ["All", "Positive", "Negative", "Neutral", "Official"];

const NewsSentiment = ({ token }) => {
    const [ticker, setTicker] = useState("RELIANCE");
    const [market, setMarket] = useState("NSE");
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [filter, setFilter] = useState("All");
    const [isHovered, setIsHovered] = useState(false);

    const fetchNews = async () => {
        if (!ticker.trim()) {
            setError("Please enter a stock ticker.");
            return;
        }

        try {
            setLoading(true);
            setError("");
            setData(null);
            setFilter("All");

            const response = await axios.get(
                `http://127.0.0.1:8000/news/analyze/${encodeURIComponent(ticker.trim())}`,
                {
                    params: { market: market, limit: 15 },
                    headers: { Authorization: `Bearer ${token}` }
                }
            );

            setData(response.data);
        } catch (err) {
            console.error("News Sentiment Error:", err);
            setError(
                err.response?.data?.detail ||
                "Unable to fetch news and sentiment."
            );
        } finally {
            setLoading(false);
        }
    };

    const formatDate = (value) => {
        if (!value) return "Date unavailable";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "Date unavailable";
        return date.toLocaleString("en-IN", {
            day: "numeric",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });
    };

    const sentimentBadge = (sentiment) => {
        if (sentiment === "Positive") return styles.badgePositive;
        if (sentiment === "Negative") return styles.badgeNegative;
        if (sentiment === "Mixed") return styles.badgeMixed;
        return styles.badgeNeutral;
    };

    const visibleArticles = data
        ? data.articles.filter((article) => {
            if (filter === "All") return true;
            if (filter === "Official") return article.is_official;
            return article.sentiment === filter;
        })
        : [];

    const renderArticle = (article) => (
        <div key={article.id} style={styles.articleCard}>
            <div style={styles.articleTop}>
                <span
                    style={{
                        ...styles.badge,
                        ...sentimentBadge(article.sentiment)
                    }}
                >
                    {article.sentiment}
                </span>

                {article.is_official && (
                    <span style={{ ...styles.badge, ...styles.badgeOfficial }}>
                        Official
                    </span>
                )}

                {article.uncertain && (
                    <span style={{ ...styles.badge, ...styles.badgeUncertain }}>
                        Unconfirmed
                    </span>
                )}

                {article.events.map((event) => (
                    <span
                        key={event}
                        style={{ ...styles.badge, ...styles.badgeEvent }}
                    >
                        {event}
                    </span>
                ))}
            </div>

            <h4 style={styles.articleTitle}>{article.title}</h4>

            {article.summary && (
                <p style={styles.articleSummary}>{article.summary}</p>
            )}

            {article.why_it_matters && (
                <p style={styles.whyText}>
                    <strong>Why it may matter: </strong>
                    {article.why_it_matters}
                </p>
            )}

            {article.uncertainty_reason && (
                <p style={styles.uncertainText}>
                    {article.uncertainty_reason}
                </p>
            )}

            <div style={styles.articleMeta}>
                <span>{article.source}</span>
                <span>{formatDate(article.published_at)}</span>
                {article.url ? (
                    <a
                        href={article.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={styles.link}
                    >
                        Read source
                    </a>
                ) : (
                    <span>No link available</span>
                )}
            </div>
        </div>
    );

    return (
        <div style={styles.container}>
            {/* HEADER */}
            <div style={styles.header}>
                <h2 style={styles.heading}>News and Sentiment Agent</h2>
                <p style={styles.subtitle}>
                    Analyze recent financial news and company announcements,
                    detect key corporate events and classify sentiment.
                </p>
            </div>

            {/* CONTROLS */}
            <div style={styles.controlBar}>
                <div style={styles.inputGroup}>
                    <label style={styles.controlLabel}>Ticker Symbol</label>
                    <input
                        type="text"
                        value={ticker}
                        onChange={(e) => setTicker(e.target.value.toUpperCase())}
                        onKeyDown={(e) => e.key === "Enter" && fetchNews()}
                        placeholder="e.g. RELIANCE"
                        style={styles.input}
                    />
                </div>

                <div style={styles.inputGroup}>
                    <label style={styles.controlLabel}>Exchange</label>
                    <select
                        value={market}
                        onChange={(e) => setMarket(e.target.value)}
                        style={styles.select}
                    >
                        <option value="NSE">NSE</option>
                        <option value="BSE">BSE</option>
                        <option value="NYSE">NYSE</option>
                        <option value="NASDAQ">NASDAQ</option>
                    </select>
                </div>

                <button
                    onClick={fetchNews}
                    disabled={loading}
                    onMouseEnter={() => setIsHovered(true)}
                    onMouseLeave={() => setIsHovered(false)}
                    style={{
                        ...styles.button,
                        ...(loading ? styles.buttonDisabled : {}),
                        ...(isHovered && !loading ? styles.buttonHover : {})
                    }}
                >
                    {loading ? "Analyzing..." : "Analyze News"}
                </button>
            </div>

            {loading && (
                <div style={styles.loadingBanner}>
                    Retrieving recent news and classifying sentiment...
                </div>
            )}

            {error && <div style={styles.errorBanner}>{error}</div>}

            {data && (
                <div style={styles.results}>
                    {/* OVERALL SUMMARY */}
                    <div style={styles.summaryCard}>
                        <div style={styles.summaryHeader}>
                            <h3 style={styles.summaryTitle}>Sentiment Overview</h3>
                            <span style={styles.tickerBadge}>{data.ticker}</span>
                        </div>

                        <div style={styles.statsRow}>
                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Overall</span>
                                <span
                                    style={{
                                        ...styles.badge,
                                        ...sentimentBadge(data.overall.sentiment),
                                        fontSize: "14px"
                                    }}
                                >
                                    {data.overall.sentiment}
                                </span>
                            </div>
                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Positive</span>
                                <span style={{ ...styles.statValue, color: "#15803d" }}>
                                    {data.overall.positive}
                                </span>
                            </div>
                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Negative</span>
                                <span style={{ ...styles.statValue, color: "#dc2626" }}>
                                    {data.overall.negative}
                                </span>
                            </div>
                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Neutral</span>
                                <span style={{ ...styles.statValue, color: "#475569" }}>
                                    {data.overall.neutral}
                                </span>
                            </div>
                        </div>

                        <p style={styles.summaryText}>{data.summary}</p>
                    </div>

                    {/* CONFLICTING REPORTS */}
                    {data.conflicts.length > 0 && (
                        <div style={styles.conflictBox}>
                            <h3 style={styles.sectionHeading}>
                                Conflicting Reports
                            </h3>
                            {data.conflicts.map((conflict) => (
                                <div key={conflict.event} style={styles.conflictItem}>
                                    <p style={styles.conflictMessage}>
                                        {conflict.message}
                                    </p>
                                    <div style={styles.conflictColumns}>
                                        <div>
                                            <strong style={{ color: "#15803d" }}>
                                                Positive
                                            </strong>
                                            <ul style={styles.list}>
                                                {conflict.positive_headlines.map((t) => (
                                                    <li key={t}>{t}</li>
                                                ))}
                                            </ul>
                                        </div>
                                        <div>
                                            <strong style={{ color: "#dc2626" }}>
                                                Negative
                                            </strong>
                                            <ul style={styles.list}>
                                                {conflict.negative_headlines.map((t) => (
                                                    <li key={t}>{t}</li>
                                                ))}
                                            </ul>
                                        </div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}

                    {/* KEY EVENTS */}
                    {data.key_events.length > 0 && (
                        <>
                            <h3 style={styles.sectionHeading}>
                                Key Corporate Events
                            </h3>
                            {data.key_events.slice(0, 5).map(renderArticle)}
                        </>
                    )}

                    {/* OFFICIAL ANNOUNCEMENTS */}
                    <h3 style={styles.sectionHeading}>
                        Official Company Announcements
                    </h3>
                    {data.official_announcements.length > 0 ? (
                        data.official_announcements.map(renderArticle)
                    ) : (
                        <div style={styles.emptyBox}>
                            No official press releases were found in Yahoo Finance
                            for this company.
                        </div>
                    )}

                    {/* ALL ARTICLES */}
                    <div style={styles.filterRow}>
                        <h3 style={{ ...styles.sectionHeading, margin: 0 }}>
                            All News
                        </h3>
                        <div style={styles.filterGroup}>
                            {FILTERS.map((name) => (
                                <button
                                    key={name}
                                    onClick={() => setFilter(name)}
                                    style={{
                                        ...styles.filterButton,
                                        ...(filter === name
                                            ? styles.filterButtonActive
                                            : {})
                                    }}
                                >
                                    {name}
                                </button>
                            ))}
                        </div>
                    </div>

                    {visibleArticles.length > 0 ? (
                        visibleArticles.map(renderArticle)
                    ) : (
                        <div style={styles.emptyBox}>
                            No articles match this filter.
                        </div>
                    )}

                    <p style={styles.disclaimer}>
                        Source: {data.source} | Retrieved:{" "}
                        {formatDate(data.retrieved_at)}
                        <br />
                        {data.disclaimer}
                    </p>
                </div>
            )}
        </div>
    );
};


const styles = {
    container: {
        padding: "32px 24px",
        maxWidth: "1280px",
        margin: "0 auto",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        width: "100%",
        boxSizing: "border-box",
        minHeight: "100vh"
    },

    header: { marginBottom: "24px" },

    heading: {
        fontSize: "26px",
        fontWeight: "700",
        color: "#4C2365",
        letterSpacing: "-0.02em",
        margin: "0 0 6px 0"
    },

    subtitle: { color: "#786B82", fontSize: "15px", margin: 0 },

    controlBar: {
        display: "flex",
        flexWrap: "wrap",
        alignItems: "flex-end",
        gap: "16px",
        padding: "20px",
        backgroundColor: "#FFFFFF",
        borderRadius: "14px",
        border: "1px solid #E9DDEC",
        boxShadow: "0 2px 8px rgba(76, 35, 101, 0.05)"
    },

    inputGroup: { display: "flex", flexDirection: "column", gap: "6px" },

    controlLabel: {
        fontSize: "13px",
        fontWeight: "600",
        color: "#786B82"
    },

    input: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        outline: "none"
    },

    select: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        cursor: "pointer",
        outline: "none"
    },

    button: {
        padding: "11px 22px",
        borderRadius: "8px",
        border: "none",
        background: "linear-gradient(135deg, #4C2365, #7F5D99)",
        color: "#FFFFFF",
        fontSize: "14px",
        fontWeight: "600",
        cursor: "pointer",
        boxShadow: "0 4px 10px rgba(76, 35, 101, 0.18)",
        transition: "all 0.25s ease"
    },

    buttonHover: {
        background: "linear-gradient(135deg, #3D1955, #6B408B)",
        transform: "translateY(-2px)",
        boxShadow: "0 6px 14px rgba(76, 35, 101, 0.23)"
    },

    buttonDisabled: {
        background: "#C9BBD2",
        cursor: "not-allowed",
        boxShadow: "none"
    },

    loadingBanner: {
        marginTop: "16px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#F3EBF8",
        border: "1px solid #DCCBE7",
        color: "#5B3475",
        fontSize: "14px"
    },

    errorBanner: {
        marginTop: "16px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#FFF1F2",
        border: "1px solid #F5C8CF",
        color: "#B4233A",
        fontSize: "14px"
    },

    results: { marginTop: "20px" },

    summaryCard: {
        padding: "24px",
        borderRadius: "14px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        boxShadow: "0 2px 8px rgba(76, 35, 101, 0.05)",
        marginBottom: "12px"
    },

    summaryHeader: {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        paddingBottom: "14px",
        marginBottom: "18px",
        borderBottom: "1px solid #F0E9F4"
    },

    summaryTitle: {
        fontSize: "18px",
        fontWeight: "700",
        color: "#4C2365",
        margin: 0
    },

    tickerBadge: {
        padding: "4px 12px",
        borderRadius: "999px",
        backgroundColor: "#F3EBF8",
        color: "#5B3475",
        fontSize: "12px",
        fontWeight: "700",
        letterSpacing: "0.03em"
    },

    statsRow: {
        display: "flex",
        flexWrap: "wrap",
        gap: "16px",
        marginBottom: "16px"
    },

    statBox: {
        display: "flex",
        flexDirection: "column",
        gap: "6px",
        minWidth: "110px",
        padding: "14px 18px",
        borderRadius: "12px",
        backgroundColor: "#FAF7FC",
        border: "1px solid #E9DDEC"
    },

    statLabel: {
        fontSize: "12px",
        color: "#786B82",
        fontWeight: "600"
    },

    statValue: {
        fontSize: "24px",
        fontWeight: "800",
        color: "#4C2365"
    },

    summaryText: {
        color: "#5B3475",
        fontSize: "14px",
        lineHeight: "1.6",
        margin: 0
    },

    sectionHeading: {
        fontSize: "17px",
        fontWeight: "700",
        color: "#4C2365",
        margin: "28px 0 14px 0"
    },

    conflictBox: {
        padding: "18px 20px",
        borderRadius: "14px",
        backgroundColor: "#FFF9E9",
        border: "1px solid #FDE3A7",
        marginTop: "16px"
    },

    conflictItem: { marginBottom: "10px" },

    conflictMessage: {
        fontWeight: "600",
        color: "#92400E",
        margin: "0 0 8px 0",
        fontSize: "14px"
    },

    conflictColumns: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
        gap: "16px",
        fontSize: "13px",
        color: "#5B3475"
    },

    list: {
        margin: "6px 0 0 0",
        paddingLeft: "18px",
        lineHeight: "1.5"
    },

    articleCard: {
        padding: "18px 20px",
        borderRadius: "12px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        boxShadow: "0 2px 8px rgba(76, 35, 101, 0.04)",
        marginBottom: "12px"
    },

    articleTop: {
        display: "flex",
        flexWrap: "wrap",
        gap: "8px",
        marginBottom: "10px"
    },

    articleTitle: {
        fontSize: "16px",
        fontWeight: "700",
        color: "#4C2365",
        margin: "0 0 6px 0",
        lineHeight: "1.4"
    },

    articleSummary: {
        fontSize: "14px",
        color: "#786B82",
        lineHeight: "1.55",
        margin: "0 0 8px 0"
    },

    whyText: {
        fontSize: "13px",
        color: "#5B3475",
        backgroundColor: "#F3EBF8",
        border: "1px solid #E9DDEC",
        padding: "8px 12px",
        borderRadius: "8px",
        margin: "0 0 8px 0",
        lineHeight: "1.5"
    },

    uncertainText: {
        fontSize: "13px",
        color: "#B45309",
        margin: "0 0 8px 0"
    },

    articleMeta: {
        display: "flex",
        flexWrap: "wrap",
        gap: "16px",
        fontSize: "12px",
        color: "#93839D"
    },

    link: {
        color: "#6B3B88",
        fontWeight: "600",
        textDecoration: "none"
    },

    badge: {
        padding: "3px 10px",
        borderRadius: "999px",
        fontSize: "12px",
        fontWeight: "700"
    },

    badgePositive: {
        backgroundColor: "#DCFCE7",
        color: "#15803D"
    },

    badgeNegative: {
        backgroundColor: "#FEE2E2",
        color: "#DC2626"
    },

    badgeNeutral: {
        backgroundColor: "#F3EBF8",
        color: "#5B3475"
    },

    badgeMixed: {
        backgroundColor: "#FEF3C7",
        color: "#B45309"
    },

    badgeOfficial: {
        backgroundColor: "#EDE2F4",
        color: "#4C2365"
    },

    badgeUncertain: {
        backgroundColor: "#FFEDD5",
        color: "#C2410C"
    },

    badgeEvent: {
        backgroundColor: "#F0E7FA",
        color: "#6B3B88"
    },

    emptyBox: {
        padding: "16px",
        borderRadius: "10px",
        backgroundColor: "#FFFFFF",
        border: "1px dashed #CDBBD9",
        color: "#786B82",
        fontSize: "14px"
    },

    filterRow: {
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "12px",
        margin: "28px 0 14px 0"
    },

    filterGroup: {
        display: "flex",
        flexWrap: "wrap",
        gap: "8px"
    },

    filterButton: {
        padding: "6px 14px",
        borderRadius: "999px",
        border: "1px solid #DFD2E8",
        backgroundColor: "#FFFFFF",
        color: "#786B82",
        fontSize: "13px",
        fontWeight: "600",
        cursor: "pointer",
        transition: "all 0.2s ease"
    },

    filterButtonActive: {
        backgroundColor: "#4C2365",
        borderColor: "#4C2365",
        color: "#FFFFFF",
        boxShadow: "0 3px 8px rgba(76, 35, 101, 0.18)"
    },

    disclaimer: {
        marginTop: "20px",
        fontSize: "12px",
        color: "#A99AB2",
        lineHeight: "1.6"
    }
};

export default NewsSentiment;