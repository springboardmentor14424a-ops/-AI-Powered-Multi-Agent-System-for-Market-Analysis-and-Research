import React, { useState } from "react";
import axios from "axios";
import {
    AreaChart,
    Area,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    ResponsiveContainer
} from "recharts";

const RiskAnalysis = ({ token }) => {
    const [ticker, setTicker] = useState("RELIANCE");
    const [market, setMarket] = useState("NSE");
    const [period, setPeriod] = useState("1y");
    const [company, setCompany] = useState("");
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [isHovered, setIsHovered] = useState(false);

    const fetchRisk = async () => {
        if (!ticker.trim()) {
            setError("Please enter a stock ticker.");
            return;
        }

        try {
            setLoading(true);
            setError("");
            setData(null);

            const params = { period: period, market: market };

            if (company.trim()) {
                params.company = company.trim();
            }

            const response = await axios.get(
                `http://127.0.0.1:8000/risk/analyze/${encodeURIComponent(ticker.trim())}`,
                {
                    params: params,
                    headers: { Authorization: `Bearer ${token}` }
                }
            );

            setData(response.data);
        } catch (err) {
            console.error("Risk Analysis Error:", err);
            setError(
                err.response?.data?.detail ||
                "Unable to fetch risk analysis."
            );
        } finally {
            setLoading(false);
        }
    };

    const formatNumber = (value, digits = 2) =>
        value != null && Number.isFinite(Number(value))
            ? Number(value).toFixed(digits)
            : "N/A";

    const formatDate = (value) => {
        if (!value) return "N/A";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return value;
        return date.toLocaleDateString("en-IN", {
            day: "numeric",
            month: "short",
            year: "numeric"
        });
    };

    const severityStyle = (severity) => {
        if (severity === "High") return styles.sevHigh;
        if (severity === "Medium") return styles.sevMedium;
        return styles.sevLow;
    };

    const riskColor = (level) => {
        if (level === "Low") return "#15803d";
        if (level === "Moderate") return "#b45309";
        if (level === "High") return "#ea580c";
        return "#dc2626";
    };

    const reliabilityColor = (level) => {
        if (level === "High") return "#15803d";
        if (level === "Medium") return "#b45309";
        return "#dc2626";
    };

    const signalStyle = (signal) => {
        if (signal === "Bullish") return styles.sigBullish;
        if (signal === "Bearish") return styles.sigBearish;
        return styles.sigNeutral;
    };

    const statusStyle = (status) => {
        if (status === "OK") return styles.sevLow;
        if (status === "Missing" || status === "Outdated") return styles.sevHigh;
        return styles.sevMedium;
    };

    const agreementColor = (agreement) => {
        if (agreement === "Aligned") return "#15803d";
        if (agreement === "Conflicting") return "#dc2626";
        return "#b45309";
    };

    const renderIssues = (title, issues) =>
        issues && issues.length > 0 ? (
            <div style={styles.card}>
                <h3 style={styles.cardTitle}>{title}</h3>
                {issues.map((issue, index) => (
                    <div key={`${issue.name}-${index}`} style={styles.issueRow}>
                        <span
                            style={{
                                ...styles.badge,
                                ...severityStyle(issue.severity)
                            }}
                        >
                            {issue.severity}
                        </span>
                        <div>
                            <div style={styles.issueName}>{issue.name}</div>
                            <div style={styles.issueDetail}>{issue.detail}</div>
                            <div style={styles.issueSource}>{issue.source}</div>
                        </div>
                    </div>
                ))}
            </div>
        ) : null;

    return (
        <div style={styles.container}>
            {/* HEADER */}
            <div style={styles.header}>
                <h2 style={styles.heading}>Risk Analysis Agent</h2>
                <p style={styles.subtitle}>
                    Combines price risk, financial risk, news and the other
                    agents' findings, and highlights where they disagree.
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
                        onKeyDown={(e) => e.key === "Enter" && fetchRisk()}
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

                <div style={styles.inputGroup}>
                    <label style={styles.controlLabel}>Price History</label>
                    <select
                        value={period}
                        onChange={(e) => setPeriod(e.target.value)}
                        style={styles.select}
                    >
                        <option value="6mo">6 Months</option>
                        <option value="1y">1 Year</option>
                        <option value="5y">5 Years</option>
                    </select>
                </div>

                <div style={styles.inputGroup}>
                    <label style={styles.controlLabel}>
                        Company name (optional)
                    </label>
                    <input
                        type="text"
                        value={company}
                        onChange={(e) => setCompany(e.target.value)}
                        onKeyDown={(e) => e.key === "Enter" && fetchRisk()}
                        placeholder="Only if fundamental data is not found"
                        style={{ ...styles.input, minWidth: "260px" }}
                    />
                </div>

                <button
                    onClick={fetchRisk}
                    disabled={loading}
                    onMouseEnter={() => setIsHovered(true)}
                    onMouseLeave={() => setIsHovered(false)}
                    style={{
                        ...styles.button,
                        ...(loading ? styles.buttonDisabled : {}),
                        ...(isHovered && !loading ? styles.buttonHover : {})
                    }}
                >
                    {loading ? "Analyzing..." : "Analyze Risk"}
                </button>
            </div>

            {loading && (
                <div style={styles.loadingBanner}>
                    Running the technical, fundamental and news agents and
                    computing risk metrics. This can take a few seconds...
                </div>
            )}

            {error && <div style={styles.errorBanner}>{error}</div>}

            {data && (
                <div style={styles.results}>
                    {/* OVERVIEW */}
                    <div style={styles.card}>
                        <div style={styles.cardHeader}>
                            <h3 style={styles.cardTitle}>Risk Overview</h3>
                            <span style={styles.tickerBadge}>
                                {data.ticker}
                                {data.company ? ` | ${data.company}` : ""}
                            </span>
                        </div>

                        <div style={styles.statsRow}>
                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Overall Risk</span>
                                <span
                                    style={{
                                        ...styles.statValue,
                                        color: riskColor(data.risk_rating.level)
                                    }}
                                >
                                    {data.risk_rating.level}
                                </span>
                                <span style={styles.statSub}>
                                    {data.risk_rating.score}/100
                                </span>
                            </div>

                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Reliability</span>
                                <span
                                    style={{
                                        ...styles.statValue,
                                        color: reliabilityColor(
                                            data.reliability.level
                                        )
                                    }}
                                >
                                    {data.reliability.level}
                                </span>
                                <span style={styles.statSub}>
                                    {data.reliability.score}/100
                                </span>
                            </div>

                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>
                                    Agent Agreement
                                </span>
                                <span
                                    style={{
                                        ...styles.statValue,
                                        fontSize: "18px",
                                        color: agreementColor(data.agreement)
                                    }}
                                >
                                    {data.agreement}
                                </span>
                            </div>

                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>
                                    Annualized Volatility
                                </span>
                                <span style={styles.statValue}>
                                    {formatNumber(
                                        data.volatility.annualized_volatility
                                    )}
                                    %
                                </span>
                                <span style={styles.statSub}>
                                    {data.volatility.level}
                                </span>
                            </div>

                            <div style={styles.statBox}>
                                <span style={styles.statLabel}>Max Drawdown</span>
                                <span
                                    style={{ ...styles.statValue, color: "#dc2626" }}
                                >
                                    {formatNumber(data.drawdown.max_drawdown)}%
                                </span>
                                <span style={styles.statSub}>
                                    {data.drawdown.recovered
                                        ? "Recovered"
                                        : "Not recovered"}
                                </span>
                            </div>
                        </div>

                        <p style={styles.summaryText}>{data.summary}</p>

                        <div style={styles.breakdownRow}>
                            {data.risk_rating.breakdown.map((item) => (
                                <div key={item.factor} style={styles.breakdownItem}>
                                    <div style={styles.breakdownLabel}>
                                        {item.factor}
                                        <span>
                                            {item.points}/{item.max}
                                        </span>
                                    </div>
                                    <div style={styles.barTrack}>
                                        <div
                                            style={{
                                                ...styles.barFill,
                                                width: `${(item.points / item.max) * 100}%`
                                            }}
                                        />
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>

                    {/* AGENT SIGNALS AND CONFLICTS */}
                    <h3 style={styles.sectionHeading}>
                        Agent Findings and Disagreements
                    </h3>

                    <div style={styles.signalGrid}>
                        {[
                            ["technical", "Technical"],
                            ["fundamental", "Fundamental"],
                            ["news", "News"]
                        ].map(([key, label]) => {
                            const signal = data.agent_signals[key];

                            return (
                                <div key={key} style={styles.signalCard}>
                                    <div style={styles.signalTop}>
                                        <span style={styles.signalLabel}>
                                            {label}
                                        </span>
                                        <span
                                            style={{
                                                ...styles.badge,
                                                ...(signal
                                                    ? signalStyle(signal.signal)
                                                    : styles.sigNeutral)
                                            }}
                                        >
                                            {signal ? signal.signal : "Unavailable"}
                                        </span>
                                    </div>
                                    <p style={styles.signalReason}>
                                        {signal
                                            ? signal.reason
                                            : "This agent produced no usable result."}
                                    </p>
                                </div>
                            );
                        })}
                    </div>

                    {data.conflicts.length > 0 ? (
                        <div style={styles.conflictBox}>
                            {data.conflicts.map((conflict, index) => (
                                <div key={index} style={styles.conflictItem}>
                                    <div style={styles.conflictHead}>
                                        <span
                                            style={{
                                                ...styles.badge,
                                                ...severityStyle(conflict.severity)
                                            }}
                                        >
                                            {conflict.severity}
                                        </span>
                                        <strong>{conflict.agents.join(" vs ")}</strong>
                                    </div>
                                    <p style={styles.conflictMessage}>
                                        {conflict.message}
                                    </p>
                                    <ul style={styles.list}>
                                        {conflict.details.map((line) => (
                                            <li key={line}>{line}</li>
                                        ))}
                                    </ul>
                                </div>
                            ))}
                        </div>
                    ) : (
                        <div style={styles.emptyBox}>
                            No conflicts were detected between the available
                            agents.
                        </div>
                    )}

                    {/* DRAWDOWN CHART */}
                    <h3 style={styles.sectionHeading}>Drawdown History</h3>
                    <div style={styles.card}>
                        <div style={styles.ddStats}>
                            <span>
                                Peak: <strong>{formatDate(data.drawdown.peak_date)}</strong>
                            </span>
                            <span>
                                Trough: <strong>{formatDate(data.drawdown.trough_date)}</strong>
                            </span>
                            <span>
                                Recovery:{" "}
                                <strong>
                                    {data.drawdown.recovery_date
                                        ? formatDate(data.drawdown.recovery_date)
                                        : "Not yet recovered"}
                                </strong>
                            </span>
                            <span>
                                Current drawdown:{" "}
                                <strong>
                                    {formatNumber(data.drawdown.current_drawdown)}%
                                </strong>
                            </span>
                        </div>

                        <div style={{ width: "100%", height: 280 }}>
                            <ResponsiveContainer>
                                <AreaChart data={data.drawdown.series}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                    <XAxis
                                        dataKey="date"
                                        tick={{ fontSize: 11 }}
                                        minTickGap={40}
                                    />
                                    <YAxis
                                        tick={{ fontSize: 11 }}
                                        tickFormatter={(v) => `${v}%`}
                                    />
                                    <Tooltip
                                        formatter={(v) => [`${v}%`, "Drawdown"]}
                                    />
                                    <Area
                                        type="monotone"
                                        dataKey="drawdown"
                                        stroke="#dc2626"
                                        fill="#fecaca"
                                    />
                                </AreaChart>
                            </ResponsiveContainer>
                        </div>
                    </div>

                    {/* VOLATILITY DETAILS */}
                    <h3 style={styles.sectionHeading}>Volatility Details</h3>
                    <div style={styles.metricGrid}>
                        {[
                            ["Current 30-day volatility", `${formatNumber(data.volatility.current_30d_volatility)}%`],
                            ["Average 30-day volatility", `${formatNumber(data.volatility.average_30d_volatility)}%`],
                            ["Volatility trend", data.volatility.trend],
                            ["1-day Value at Risk (95%)", `${formatNumber(data.volatility.value_at_risk_95)}%`],
                            ["Worst single day", `${formatNumber(data.volatility.worst_day_return)}% (${formatDate(data.volatility.worst_day_date)})`],
                            ["Excess kurtosis", formatNumber(data.volatility.excess_kurtosis)]
                        ].map(([label, value]) => (
                            <div key={label} style={styles.metricBox}>
                                <span style={styles.statLabel}>{label}</span>
                                <span style={styles.metricValue}>{value}</span>
                            </div>
                        ))}
                    </div>

                    {/* RISK LISTS */}
                    <h3 style={styles.sectionHeading}>Identified Risks</h3>
                    {renderIssues("Market Risks", data.market_risks)}
                    {renderIssues("Financial Risks", data.financial_risks)}
                    {renderIssues("News-related Risks", data.news_risks)}

                    {data.market_risks.length === 0 &&
                        data.financial_risks.length === 0 &&
                        data.news_risks.length === 0 && (
                            <div style={styles.emptyBox}>
                                No significant risks were flagged from the
                                available data.
                            </div>
                        )}

                    <div style={styles.card}>
                        <h3 style={styles.cardTitle}>
                            Sector Risks
                            {data.sector.sector ? ` | ${data.sector.sector}` : ""}
                        </h3>

                        {data.sector.industry && (
                            <p style={styles.issueSource}>
                                Industry: {data.sector.industry}
                            </p>
                        )}

                        {data.sector.market_sensitivity && (
                            <p style={styles.issueDetail}>
                                {data.sector.market_sensitivity}
                            </p>
                        )}

                        {data.sector.general_risks.length > 0 && (
                            <ul style={styles.list}>
                                {data.sector.general_risks.map((risk) => (
                                    <li key={risk}>{risk}</li>
                                ))}
                            </ul>
                        )}

                        <p style={styles.noteText}>{data.sector.note}</p>
                    </div>

                    {/* DATA QUALITY */}
                    <h3 style={styles.sectionHeading}>
                        Missing or Outdated Information
                    </h3>
                    <div style={styles.card}>
                        {data.data_quality.map((item, index) => (
                            <div key={index} style={styles.issueRow}>
                                <span
                                    style={{
                                        ...styles.badge,
                                        ...statusStyle(item.status)
                                    }}
                                >
                                    {item.status}
                                </span>
                                <div>
                                    <div style={styles.issueName}>{item.agent}</div>
                                    <div style={styles.issueDetail}>
                                        {item.message}
                                    </div>
                                </div>
                            </div>
                        ))}

                        {data.reliability.deductions.length > 0 && (
                            <>
                                <h4 style={styles.subHeading}>
                                    Why reliability is {data.reliability.level.toLowerCase()}
                                </h4>
                                <ul style={styles.list}>
                                    {data.reliability.deductions.map((line) => (
                                        <li key={line}>{line}</li>
                                    ))}
                                </ul>
                            </>
                        )}
                    </div>

                    {/* SCENARIOS */}
                    <h3 style={styles.sectionHeading}>Alternative Scenarios (next ~3 months)</h3>
                    <div style={styles.scenarioGrid}>
                        {data.scenarios.map((scenario) => (
                            <div key={scenario.name} style={styles.scenarioCard}>
                                <div style={styles.scenarioTop}>
                                    <strong>{scenario.name}</strong>
                                    <span
                                        style={{
                                            fontWeight: 800,
                                            color:
                                                scenario.move_percent > 0
                                                    ? "#15803d"
                                                    : scenario.move_percent < 0
                                                        ? "#dc2626"
                                                        : "#475569"
                                        }}
                                    >
                                        {scenario.move_percent > 0 ? "+" : ""}
                                        {formatNumber(scenario.move_percent)}%
                                    </span>
                                </div>
                                <div style={styles.scenarioPrice}>
                                    {scenario.price_low === scenario.price_high
                                        ? formatNumber(scenario.price_low)
                                        : `${formatNumber(scenario.price_low)} to ${formatNumber(scenario.price_high)}`}
                                </div>
                                <p style={styles.issueDetail}>{scenario.description}</p>
                                <ul style={styles.list}>
                                    {scenario.drivers.map((driver) => (
                                        <li key={driver}>{driver}</li>
                                    ))}
                                </ul>
                            </div>
                        ))}
                    </div>
                    <p style={styles.noteText}>
                        Scenario ranges are illustrations based on historical
                        volatility (about two-thirds of outcomes fall between the
                        bull and bear cases under a normal-return assumption).
                        They are not forecasts.
                    </p>

                    {/* UNCERTAINTY */}
                    <h3 style={styles.sectionHeading}>
                        Uncertainty and Limitations
                    </h3>
                    <div style={styles.card}>
                        <ul style={styles.list}>
                            {data.uncertainty.map((note) => (
                                <li key={note} style={{ marginBottom: "6px" }}>
                                    {note}
                                </li>
                            ))}
                        </ul>
                    </div>

                    <p style={styles.disclaimer}>
                        Source: {data.source} | Generated:{" "}
                        {new Date(data.generated_at).toLocaleString("en-IN")}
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
        color: "#0f172a",
        backgroundColor: "#f8fafc",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        width: "100%",
        boxSizing: "border-box",
        minHeight: "100vh"
    },
    header: { marginBottom: "24px" },
    heading: {
        fontSize: "26px",
        fontWeight: "700",
        color: "#0f172a",
        letterSpacing: "-0.02em",
        margin: "0 0 6px 0"
    },
    subtitle: { color: "#64748b", fontSize: "15px", margin: 0 },
    controlBar: {
        display: "flex",
        flexWrap: "wrap",
        alignItems: "flex-end",
        gap: "16px",
        padding: "20px",
        backgroundColor: "#ffffff",
        borderRadius: "14px",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)"
    },
    inputGroup: { display: "flex", flexDirection: "column", gap: "6px" },
    controlLabel: { fontSize: "13px", fontWeight: "600", color: "#64748b" },
    input: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #cbd5e1",
        fontSize: "14px",
        color: "#0f172a",
        backgroundColor: "#f8fafc"
    },
    select: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #cbd5e1",
        fontSize: "14px",
        color: "#0f172a",
        backgroundColor: "#f8fafc"
    },
    button: {
        padding: "11px 22px",
        borderRadius: "8px",
        border: "none",
        background: " #4A1D6E",
        color: "#ffffff",
        fontSize: "14px",
        fontWeight: "600",
        cursor: "pointer"
    },
    buttonHover: { background: " #563a7e" },
    buttonDisabled: { background: "#94a3b8", cursor: "not-allowed" },
    loadingBanner: {
        marginTop: "16px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#eff6ff",
        border: "1px solid #d3bffe",
        color: "#4f007c",
        fontSize: "14px"
    },
    errorBanner: {
        marginTop: "16px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#fef2f2",
        border: "1px solid #fecaca",
        color: "#dc2626",
        fontSize: "14px"
    },
    results: { marginTop: "20px" },
    card: {
        padding: "22px 24px",
        borderRadius: "14px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
        marginBottom: "14px"
    },
    cardHeader: {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexWrap: "wrap",
        gap: "8px",
        paddingBottom: "14px",
        marginBottom: "18px",
        borderBottom: "1px solid #f1f5f9"
    },
    cardTitle: { fontSize: "17px", fontWeight: "700", color: "#0f172a", margin: "0 0 12px 0" },
    tickerBadge: {
        padding: "4px 12px",
        borderRadius: "999px",
        backgroundColor: "#f1f5f9",
        color: "#334155",
        fontSize: "12px",
        fontWeight: "700"
    },
    statsRow: { display: "flex", flexWrap: "wrap", gap: "14px", marginBottom: "16px" },
    statBox: {
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        minWidth: "140px",
        padding: "14px 18px",
        borderRadius: "12px",
        backgroundColor: "#f8fafc",
        border: "1px solid #e2e8f0"
    },
    statLabel: { fontSize: "12px", color: "#64748b", fontWeight: "600" },
    statValue: { fontSize: "24px", fontWeight: "800", color: "#7c3aed" },
    statSub: { fontSize: "12px", color: "#64748b" },
    summaryText: { color: "#334155", fontSize: "14px", lineHeight: "1.6", margin: "0 0 14px 0" },
    breakdownRow: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "14px"
    },
    breakdownItem: {},
    breakdownLabel: {
        display: "flex",
        justifyContent: "space-between",
        fontSize: "12px",
        color: "#64748b",
        marginBottom: "4px"
    },
    barTrack: { height: "8px", borderRadius: "999px", backgroundColor: "#e2e8f0" },
    barFill: { height: "8px", borderRadius: "999px", backgroundColor: "#7c3aed" },
    sectionHeading: {
        fontSize: "18px",
        fontWeight: "700",
        color: "#1e293b",
        margin: "28px 0 14px 0"
    },
    subHeading: { fontSize: "14px", fontWeight: "700", margin: "16px 0 6px 0", color: "#1e293b" },
    signalGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
        gap: "14px",
        marginBottom: "14px"
    },
    signalCard: {
        padding: "16px 18px",
        borderRadius: "12px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0"
    },
    signalTop: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" },
    signalLabel: { fontWeight: "700", fontSize: "15px" },
    signalReason: { margin: 0, fontSize: "13px", color: "#475569", lineHeight: "1.5" },
    conflictBox: {
        padding: "18px 20px",
        borderRadius: "14px",
        backgroundColor: "#fffbeb",
        border: "1px solid #fde68a"
    },
    conflictItem: { marginBottom: "14px" },
    conflictHead: { display: "flex", gap: "10px", alignItems: "center", fontSize: "14px" },
    conflictMessage: { fontWeight: "600", color: "#92400e", margin: "6px 0", fontSize: "14px" },
    list: { margin: "6px 0 0 0", paddingLeft: "18px", lineHeight: "1.55", fontSize: "13px", color: "#334155" },
    ddStats: {
        display: "flex",
        flexWrap: "wrap",
        gap: "20px",
        fontSize: "13px",
        color: "#475569",
        marginBottom: "12px"
    },
    metricGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "14px"
    },
    metricBox: {
        display: "flex",
        flexDirection: "column",
        gap: "6px",
        padding: "14px 18px",
        borderRadius: "12px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0"
    },
    metricValue: { fontSize: "16px", fontWeight: "700", color: "#0f172a" },
    issueRow: { display: "flex", gap: "14px", alignItems: "flex-start", padding: "10px 0", borderBottom: "1px solid #f1f5f9" },
    issueName: { fontWeight: "700", fontSize: "14px" },
    issueDetail: { fontSize: "13px", color: "#475569", lineHeight: "1.5", margin: "2px 0" },
    issueSource: { fontSize: "12px", color: "#94a3b8" },
    badge: {
        padding: "3px 10px",
        borderRadius: "999px",
        fontSize: "12px",
        fontWeight: "700",
        whiteSpace: "nowrap"
    },
    sevHigh: { backgroundColor: "#fee2e2", color: "#dc2626" },
    sevMedium: { backgroundColor: "#fef3c7", color: "#b45309" },
    sevLow: { backgroundColor: "#dcfce7", color: "#15803d" },
    sigBullish: { backgroundColor: "#dcfce7", color: "#15803d" },
    sigBearish: { backgroundColor: "#fee2e2", color: "#dc2626" },
    sigNeutral: { backgroundColor: "#f1f5f9", color: "#475569" },
    scenarioGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))",
        gap: "14px"
    },
    scenarioCard: {
        padding: "18px 20px",
        borderRadius: "12px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0"
    },
    scenarioTop: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" },
    scenarioPrice: { fontSize: "18px", fontWeight: "800", color: "#7c3aed", marginBottom: "6px" },
    emptyBox: {
        padding: "16px",
        borderRadius: "10px",
        backgroundColor: "#ffffff",
        border: "1px dashed #cbd5e1",
        color: "#64748b",
        fontSize: "14px",
        marginBottom: "14px"
    },
    noteText: { fontSize: "12px", color: "#94a3b8", lineHeight: "1.5", margin: "10px 0 0 0" },
    disclaimer: { marginTop: "20px", fontSize: "12px", color: "#94a3b8" }
};

export default RiskAnalysis;