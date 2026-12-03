import React, { useState } from "react";
import axios from "axios";

import {
    LineChart,
    Line,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    ResponsiveContainer,
    ReferenceLine,
    ComposedChart,
    Bar
} from "recharts";


const TechnicalAnalysis = ({ token }) => {

    const [ticker, setTicker] = useState("RELIANCE");
    const [market, setMarket] = useState("NSE");
    const [period, setPeriod] = useState("1y");

    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [isHovered, setIsHovered] = useState(false);


    // ---------------------------------------------
    // FETCH TECHNICAL ANALYSIS
    // ---------------------------------------------

    const fetchAnalysis = async () => {

        if (!ticker.trim()) {
            setError("Please enter a stock ticker.");
            return;
        }

        try {

            setLoading(true);
            setError("");
            setData(null);

            const response = await axios.get(
                `http://127.0.0.1:8000/technical/analyze/${encodeURIComponent(ticker.trim())}`,
                {
                    params: {
                        period: period,
                        market: market
                    },
                    headers: {
                        Authorization: `Bearer ${token}`
                    }
                }
            );

            setData(response.data);

        } catch (err) {

            console.error("Technical Analysis Error:", err);

            setError(
                err.response?.data?.detail ||
                "Unable to fetch technical analysis."
            );

        } finally {

            setLoading(false);

        }
    };


    // ---------------------------------------------
    // FORMAT VALUES & STYLES
    // ---------------------------------------------

    const formatValue = (value) => {
        return value != null && Number.isFinite(Number(value))
            ? Number(value).toFixed(2)
            : "N/A";
    };

    const getStatusStyle = (status) => {
        if (status === "Overbought" || status === "Bearish" || status === "High") {
            return styles.bearish;
        }
        if (status === "Oversold" || status === "Bullish" || status === "Low") {
            return styles.bullish;
        }
        if (status === "Moderate") {
            return styles.warning;
        }
        return styles.neutral;
    };

    const getConditionCardAccent = (condition) => {
        if (!condition.detected) {
            return styles.conditionCardNeutral;
        }
        if (condition.category === "Bullish") {
            return styles.conditionCardBullish;
        }
        if (condition.category === "Bearish") {
            return styles.conditionCardBearish;
        }
        if (condition.category === "Risk") {
            return styles.conditionCardRisk;
        }
        return styles.conditionCardNeutral;
    };

    const getConditionBadgeStyle = (condition) => {
        if (!condition.detected) {
            return styles.neutralBadge;
        }
        if (condition.category === "Bullish") {
            return styles.bullishBadge;
        }
        if (condition.category === "Bearish") {
            return styles.bearishBadge;
        }
        if (condition.category === "Risk") {
            return styles.riskBadge;
        }
        return styles.neutralBadge;
    };


    return (
        <div style={styles.container}>

            {/* HEADER */}
            <div style={styles.header}>
                <h2 style={styles.heading}>
                    Technical Analysis Agent
                </h2>
                <p style={styles.subtitle}>
                    Analyze historical stock prices using SMA, EMA, RSI, MACD, and volatility indicators.
                </p>
            </div>


            {/* STOCK SELECTION CONTROLS */}
            <div style={styles.controlBar}>
                <div style={styles.inputGroup}>
                    <label style={styles.controlLabel}>Ticker Symbol</label>
                    <input
                        type="text"
                        value={ticker}
                        onChange={(e) => setTicker(e.target.value.toUpperCase())}
                        onKeyDown={(e) => e.key === "Enter" && fetchAnalysis()}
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
                    <label style={styles.controlLabel}>Timeframe</label>
                    <select
                        value={period}
                        onChange={(e) => setPeriod(e.target.value)}
                        style={styles.select}
                    >
                        <option value="3mo">3 Months</option>
                        <option value="6mo">6 Months</option>
                        <option value="1y">1 Year</option>
                        <option value="5y">5 Years</option>
                    </select>
                </div>

                <button
                    onClick={fetchAnalysis}
                    disabled={loading}
                    onMouseEnter={() => setIsHovered(true)}
                    onMouseLeave={() => setIsHovered(false)}
                    style={{
                        ...styles.button,
                        ...(loading ? styles.buttonDisabled : {}),
                        ...(isHovered && !loading ? styles.buttonHover : {})
                    }}
                >
                    {loading ? "Analyzing..." : "Analyze Stock"}
                </button>
            </div>


            {/* LOADING & ERROR BANNERS */}
            {loading && (
                <div style={styles.loadingBanner}>
                    Fetching historical stock data and computing indicators...
                </div>
            )}

            {error && (
                <div style={styles.errorBanner}>
                    {error}
                </div>
            )}


            {/* ANALYSIS RESULTS */}
            {data && (
                <div style={styles.resultsWrapper}>

                    {/* ---------------------------------
                        MOVING AVERAGE INDICATORS
                    --------------------------------- */}
                    <h3 style={styles.sectionHeading}>
                        Moving Average Indicators
                    </h3>

                    <div style={styles.cards}>
                        <div style={{ ...styles.card, ...styles.primaryCard }}>
                            <span style={styles.cardLabel}>Latest Price</span>
                            <h3 style={styles.primaryCardValue}>
                                {formatValue(data.latest_price)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>SMA 20</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.sma_20)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>SMA 50</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.sma_50)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>EMA 20</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.ema_20)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>EMA 50</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.ema_50)}
                            </h3>
                        </div>
                    </div>


                    {/* ---------------------------------
                        RSI INDICATOR CARDS
                    --------------------------------- */}
                    <h3 style={styles.sectionHeading}>
                        Relative Strength Index (RSI)
                    </h3>

                    <div style={styles.cards}>
                        <div style={styles.card}>
                            <span style={styles.cardLabel}>RSI (14)</span>
                            <h2 style={styles.rsiValue}>
                                {formatValue(data.indicators.rsi)}
                            </h2>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>RSI Condition</span>
                            <h3 style={getStatusStyle(data.indicators.rsi_status)}>
                                {data.indicators.rsi_status || "N/A"}
                            </h3>
                        </div>
                    </div>


                    {/* ---------------------------------
                        MACD INDICATOR CARDS
                    --------------------------------- */}
                    <h3 style={styles.sectionHeading}>
                        Moving Average Convergence Divergence (MACD)
                    </h3>

                    <div style={styles.cards}>
                        <div style={styles.card}>
                            <span style={styles.cardLabel}>MACD Line</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.macd)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>Signal Line</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.macd_signal)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>MACD Histogram</span>
                            <h3 style={styles.cardValue}>
                                {formatValue(data.indicators.macd_histogram)}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>MACD Condition</span>
                            <h3 style={getStatusStyle(data.indicators.macd_status)}>
                                {data.indicators.macd_status || "N/A"}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>MACD Crossover</span>
                            <h3 style={styles.signalText}>
                                {data.indicators.macd_crossover || "N/A"}
                            </h3>
                        </div>
                    </div>


                    {/* ---------------------------------
                        HISTORICAL VOLATILITY
                    --------------------------------- */}
                    <h3 style={styles.sectionHeading}>
                        Historical Volatility
                    </h3>

                    <div style={styles.cards}>
                        <div style={styles.card}>
                            <span style={styles.cardLabel}>Annualized Volatility</span>
                            <h2 style={styles.volatilityValue}>
                                {data.historical_volatility?.value != null
                                    ? `${formatValue(data.historical_volatility.value)}%`
                                    : "N/A"}
                            </h2>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>Volatility Level</span>
                            <h3 style={getStatusStyle(data.historical_volatility?.level)}>
                                {data.historical_volatility?.level || "N/A"}
                            </h3>
                        </div>

                        <div style={styles.card}>
                            <span style={styles.cardLabel}>Calculation Type</span>
                            <h3 style={styles.cardValue}>
                                {data.historical_volatility?.period || "N/A"}
                            </h3>
                        </div>
                    </div>

                    <p style={styles.helperText}>
                        Historical volatility measures the annualized variation in a stock's daily returns. Higher volatility indicates greater price fluctuations.
                    </p>


                    {/* ---------------------------------
                        TECHNICAL SUMMARY
                    --------------------------------- */}
                    <div style={styles.summary}>
                        <div style={styles.summaryHeader}>
                            <h3 style={styles.summaryTitle}>Technical Summary</h3>
                            <span style={styles.tickerBadge}>{data.ticker}</span>
                        </div>

                        <div style={styles.summaryGrid}>
                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>Overall Trend</span>
                                <span style={styles.summaryValue}>{data.trend}</span>
                            </div>

                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>Current SMA Signal</span>
                                <span style={styles.summaryValue}>{data.current_signal}</span>
                            </div>

                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>Last SMA Crossover</span>
                                <span style={styles.summaryValue}>
                                    {data.last_crossover
                                        ? `${data.last_crossover.signal} (${data.last_crossover.date})`
                                        : "No crossover detected"}
                                </span>
                            </div>

                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>RSI Condition</span>
                                <span style={styles.summaryValue}>{data.indicators.rsi_status}</span>
                            </div>

                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>MACD Condition</span>
                                <span style={styles.summaryValue}>{data.indicators.macd_status}</span>
                            </div>

                            <div style={styles.summaryItem}>
                                <span style={styles.summaryLabel}>MACD Crossover</span>
                                <span style={styles.summaryValue}>{data.indicators.macd_crossover}</span>
                            </div>
                        </div>

                        <div style={styles.analysisCallout}>
                            {data.analysis}
                        </div>
                    </div>


                    {/* ---------------------------------
                        PREDEFINED TECHNICAL CONDITIONS
                    --------------------------------- */}
                    <div style={styles.conditionsContainer}>
                        <h3 style={styles.sectionHeading}>
                            Predefined Technical Conditions
                        </h3>

                        <p style={styles.helperText}>
                            Automated screening across recent moving average crossovers, RSI thresholds, MACD crossovers, and volatility risk.
                        </p>

                        {data.technical_conditions && data.technical_conditions.length > 0 ? (
                            <div style={styles.conditionsGrid}>
                                {data.technical_conditions.map((condition, index) => (
                                    <div
                                        key={`${condition.name}-${index}`}
                                        style={{
                                            ...styles.conditionCard,
                                            ...getConditionCardAccent(condition)
                                        }}
                                    >
                                        <div style={styles.conditionHeader}>
                                            <h4 style={styles.conditionName}>
                                                {condition.name}
                                            </h4>

                                            <span
                                                style={{
                                                    ...styles.conditionBadge,
                                                    ...getConditionBadgeStyle(condition)
                                                }}
                                            >
                                                {condition.detected
                                                    ? `Detected · ${condition.category}`
                                                    : "Not Detected"}
                                            </span>
                                        </div>

                                        <p style={styles.conditionExplanation}>
                                            {condition.explanation}
                                        </p>
                                    </div>
                                ))}
                            </div>
                        ) : (
                            <p style={styles.helperText}>
                                No technical conditions available.
                            </p>
                        )}
                    </div>


                    {/* ---------------------------------
                        HISTORICAL PRICE CHART
                    --------------------------------- */}
                    <div style={styles.chartContainer}>
                        <h3 style={styles.chartTitle}>Historical Price & Moving Averages</h3>

                        <ResponsiveContainer width="100%" height={420}>
                            <LineChart
                                data={data.chart_data}
                                margin={{ top: 20, right: 30, left: 10, bottom: 10 }}
                            >
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis
                                    dataKey="date"
                                    minTickGap={35}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <YAxis
                                    domain={["auto", "auto"]}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <Tooltip
                                    contentStyle={styles.tooltipStyle}
                                />
                                <Legend wrapperStyle={{ paddingTop: "10px" }} />

                                <Line
                                    type="monotone"
                                    dataKey="close"
                                    name="Closing Price"
                                    stroke="#2563eb"
                                    strokeWidth={2.2}
                                    dot={false}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="sma_20"
                                    name="SMA 20"
                                    stroke="#16a34a"
                                    strokeWidth={1.8}
                                    dot={false}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="sma_50"
                                    name="SMA 50"
                                    stroke="#f59e0b"
                                    strokeWidth={1.8}
                                    dot={false}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="ema_20"
                                    name="EMA 20"
                                    stroke="#9333ea"
                                    strokeWidth={1.8}
                                    dot={false}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="ema_50"
                                    name="EMA 50"
                                    stroke="#dc2626"
                                    strokeWidth={1.8}
                                    dot={false}
                                />
                            </LineChart>
                        </ResponsiveContainer>
                    </div>


                    {/* ---------------------------------
                        RSI CHART
                    --------------------------------- */}
                    <div style={styles.chartContainer}>
                        <h3 style={styles.chartTitle}>Relative Strength Index (RSI 14)</h3>

                        <p style={styles.chartDescription}>
                            RSI measures momentum. Values above 70 indicate potentially overbought conditions, while values below 30 indicate potentially oversold conditions.
                        </p>

                        <ResponsiveContainer width="100%" height={320}>
                            <LineChart
                                data={data.chart_data}
                                margin={{ top: 20, right: 30, left: 10, bottom: 10 }}
                            >
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis
                                    dataKey="date"
                                    minTickGap={35}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <YAxis
                                    domain={[0, 100]}
                                    ticks={[0, 30, 50, 70, 100]}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <Tooltip contentStyle={styles.tooltipStyle} />
                                <Legend wrapperStyle={{ paddingTop: "10px" }} />

                                <ReferenceLine
                                    y={70}
                                    stroke="#dc2626"
                                    strokeDasharray="5 5"
                                    label={{
                                        value: "Overbought (70)",
                                        position: "insideTopRight",
                                        fill: "#dc2626",
                                        fontSize: 11
                                    }}
                                />
                                <ReferenceLine
                                    y={30}
                                    stroke="#16a34a"
                                    strokeDasharray="5 5"
                                    label={{
                                        value: "Oversold (30)",
                                        position: "insideBottomRight",
                                        fill: "#16a34a",
                                        fontSize: 11
                                    }}
                                />
                                <ReferenceLine
                                    y={50}
                                    stroke="#94a3b8"
                                    strokeDasharray="3 3"
                                />
                                <Line
                                    type="monotone"
                                    dataKey="rsi"
                                    name="RSI (14)"
                                    stroke="#9333ea"
                                    strokeWidth={2}
                                    dot={false}
                                    connectNulls={false}
                                />
                            </LineChart>
                        </ResponsiveContainer>
                    </div>


                    {/* ---------------------------------
                        MACD CHART
                    --------------------------------- */}
                    <div style={styles.chartContainer}>
                        <h3 style={styles.chartTitle}>MACD Indicator (12, 26, 9)</h3>

                        <p style={styles.chartDescription}>
                            MACD compares short-term and long-term momentum. The histogram shows the difference between the MACD line and Signal line.
                        </p>

                        <ResponsiveContainer width="100%" height={350}>
                            <ComposedChart
                                data={data.chart_data}
                                margin={{ top: 20, right: 30, left: 10, bottom: 10 }}
                            >
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis
                                    dataKey="date"
                                    minTickGap={35}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <YAxis
                                    domain={["auto", "auto"]}
                                    tick={{ fontSize: 11, fill: "#64748b" }}
                                />
                                <Tooltip contentStyle={styles.tooltipStyle} />
                                <Legend wrapperStyle={{ paddingTop: "10px" }} />

                                <ReferenceLine
                                    y={0}
                                    stroke="#94a3b8"
                                    strokeDasharray="4 4"
                                />
                                <Bar
                                    dataKey="macd_histogram"
                                    name="MACD Histogram"
                                    fill="#cbd5e1"
                                    barSize={4}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="macd"
                                    name="MACD Line"
                                    stroke="#2563eb"
                                    strokeWidth={2}
                                    dot={false}
                                    connectNulls={false}
                                />
                                <Line
                                    type="monotone"
                                    dataKey="macd_signal"
                                    name="Signal Line"
                                    stroke="#f59e0b"
                                    strokeWidth={2}
                                    dot={false}
                                    connectNulls={false}
                                />
                            </ComposedChart>
                        </ResponsiveContainer>
                    </div>

                </div>
            )}

        </div>
    );
};


// ---------------------------------------------
// ENHANCED COMPONENT STYLING
// ---------------------------------------------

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

    header: {
        marginBottom: "24px"
    },

    heading: {
        fontSize: "26px",
        fontWeight: "700",
        color: "#0f172a",
        letterSpacing: "-0.02em",
        margin: "0 0 6px 0"
    },

    subtitle: {
        color: "#64748b",
        fontSize: "15px",
        margin: 0
    },

    controlBar: {
        display: "flex",
        flexWrap: "wrap",
        alignItems: "flex-end",
        gap: "16px",
        padding: "20px",
        backgroundColor: "#ffffff",
        borderRadius: "14px",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
        marginBottom: "28px"
    },

    inputGroup: {
        display: "flex",
        flexDirection: "column",
        gap: "6px"
    },

    controlLabel: {
        fontSize: "12px",
        fontWeight: "600",
        textTransform: "uppercase",
        letterSpacing: "0.04em",
        color: "#64748b"
    },

    input: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #cbd5e1",
        fontSize: "14px",
        fontWeight: "600",
        color: "#0f172a",
        minWidth: "170px",
        outline: "none",
        backgroundColor: "#f8fafc"
    },

    select: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #cbd5e1",
        fontSize: "14px",
        fontWeight: "500",
        color: "#0f172a",
        minWidth: "130px",
        backgroundColor: "#f8fafc",
        cursor: "pointer",
        outline: "none"
    },

    button: {
        padding: "11px 24px",
        border: "none",
        borderRadius: "8px",
        background: "#2563eb",
        color: "#ffffff",
        cursor: "pointer",
        fontWeight: "600",
        fontSize: "14px",
        transition: "background-color 0.15s ease, transform 0.1s ease",
        boxShadow: "0 1px 2px rgba(37, 99, 235, 0.25)"
    },

    buttonHover: {
        background: "#1d4ed8"
    },

    buttonDisabled: {
        background: "#94a3b8",
        cursor: "not-allowed",
        boxShadow: "none"
    },

    loadingBanner: {
        padding: "14px 18px",
        borderRadius: "10px",
        backgroundColor: "#eff6ff",
        border: "1px solid #bfdbfe",
        color: "#1d4ed8",
        fontSize: "14px",
        fontWeight: "500",
        marginBottom: "24px"
    },

    errorBanner: {
        padding: "14px 18px",
        borderRadius: "10px",
        backgroundColor: "#fef2f2",
        border: "1px solid #fecaca",
        color: "#dc2626",
        fontSize: "14px",
        fontWeight: "500",
        marginBottom: "24px"
    },

    resultsWrapper: {
        display: "flex",
        flexDirection: "column"
    },

    sectionHeading: {
        fontSize: "17px",
        fontWeight: "700",
        color: "#1e293b",
        marginTop: "24px",
        marginBottom: "14px",
        letterSpacing: "-0.01em"
    },

    cards: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))",
        gap: "16px",
        marginBottom: "12px"
    },

    card: {
        padding: "18px 20px",
        borderRadius: "12px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 2px rgba(15, 23, 42, 0.03)",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: "8px"
    },

    primaryCard: {
        backgroundColor: "#eff6ff",
        border: "1px solid #bfdbfe"
    },

    cardLabel: {
        fontSize: "12px",
        fontWeight: "600",
        textTransform: "uppercase",
        letterSpacing: "0.04em",
        color: "#64748b"
    },

    cardValue: {
        fontSize: "22px",
        fontWeight: "700",
        color: "#0f172a",
        margin: 0
    },

    primaryCardValue: {
        fontSize: "24px",
        fontWeight: "800",
        color: "#1d4ed8",
        margin: 0
    },

    rsiValue: {
        color: "#7c3aed",
        fontSize: "24px",
        fontWeight: "800",
        margin: 0
    },

    volatilityValue: {
        color: "#7c3aed",
        fontSize: "24px",
        fontWeight: "800",
        margin: 0
    },

    bullish: {
        color: "#15803d",
        fontSize: "18px",
        fontWeight: "700",
        margin: 0
    },

    bearish: {
        color: "#dc2626",
        fontSize: "18px",
        fontWeight: "700",
        margin: 0
    },

    warning: {
        color: "#b45309",
        fontSize: "18px",
        fontWeight: "700",
        margin: 0
    },

    neutral: {
        color: "#475569",
        fontSize: "18px",
        fontWeight: "700",
        margin: 0
    },

    signalText: {
        fontSize: "16px",
        fontWeight: "700",
        color: "#2563eb",
        margin: 0
    },

    helperText: {
        color: "#64748b",
        fontSize: "13px",
        marginTop: "6px",
        marginBottom: "16px",
        lineHeight: "1.5"
    },

    summary: {
        padding: "24px",
        borderRadius: "14px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
        marginTop: "20px",
        marginBottom: "12px"
    },

    summaryHeader: {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        paddingBottom: "14px",
        marginBottom: "18px",
        borderBottom: "1px solid #f1f5f9"
    },

    summaryTitle: {
        fontSize: "18px",
        fontWeight: "700",
        color: "#0f172a",
        margin: 0
    },

    tickerBadge: {
        padding: "4px 12px",
        borderRadius: "999px",
        backgroundColor: "#f1f5f9",
        color: "#334155",
        fontSize: "12px",
        fontWeight: "700",
        letterSpacing: "0.03em"
    },

    summaryGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "16px",
        marginBottom: "18px"
    },

    summaryItem: {
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        padding: "12px 14px",
        borderRadius: "8px",
        backgroundColor: "#f8fafc"
    },

    summaryLabel: {
        fontSize: "12px",
        fontWeight: "600",
        color: "#64748b"
    },

    summaryValue: {
        fontSize: "14px",
        fontWeight: "700",
        color: "#0f172a"
    },

    analysisCallout: {
        padding: "14px 16px",
        borderRadius: "10px",
        backgroundColor: "#f8fafc",
        borderLeft: "4px solid #2563eb",
        color: "#334155",
        fontSize: "14px",
        lineHeight: "1.6"
    },

    conditionsContainer: {
        marginTop: "8px",
        marginBottom: "24px"
    },

    conditionsGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(270px, 1fr))",
        gap: "16px"
    },

    conditionCard: {
        padding: "20px",
        borderRadius: "12px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 2px rgba(15, 23, 42, 0.03)",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between"
    },

    conditionCardNeutral: {
        borderTop: "3px solid #cbd5e1"
    },

    conditionCardBullish: {
        borderTop: "3px solid #16a34a"
    },

    conditionCardBearish: {
        borderTop: "3px solid #dc2626"
    },

    conditionCardRisk: {
        borderTop: "3px solid #d97706"
    },

    conditionHeader: {
        display: "flex",
        justifyContent: "space-between",
        alignItems: "flex-start",
        flexWrap: "wrap",
        gap: "10px"
    },

    conditionName: {
        fontSize: "15px",
        fontWeight: "700",
        color: "#0f172a",
        margin: 0
    },

    conditionBadge: {
        padding: "4px 10px",
        borderRadius: "999px",
        fontSize: "11px",
        fontWeight: "700",
        letterSpacing: "0.02em"
    },

    bullishBadge: {
        backgroundColor: "#dcfce7",
        color: "#15803d"
    },

    bearishBadge: {
        backgroundColor: "#fee2e2",
        color: "#dc2626"
    },

    riskBadge: {
        backgroundColor: "#fef3c7",
        color: "#b45309"
    },

    neutralBadge: {
        backgroundColor: "#f1f5f9",
        color: "#475569"
    },

    conditionExplanation: {
        fontSize: "13px",
        color: "#475569",
        lineHeight: "1.6",
        marginTop: "12px",
        marginBottom: 0
    },

    chartContainer: {
        padding: "24px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        borderRadius: "14px",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
        width: "100%",
        boxSizing: "border-box",
        marginBottom: "24px"
    },

    chartTitle: {
        fontSize: "17px",
        fontWeight: "700",
        color: "#0f172a",
        margin: "0 0 6px 0"
    },

    chartDescription: {
        color: "#64748b",
        fontSize: "13px",
        marginTop: 0,
        marginBottom: "20px",
        lineHeight: "1.5"
    },

    tooltipStyle: {
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        borderRadius: "10px",
        boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
        fontSize: "12px"
    }
};


export default TechnicalAnalysis;