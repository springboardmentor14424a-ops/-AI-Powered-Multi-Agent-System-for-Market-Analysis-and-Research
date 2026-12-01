
import React, { useState } from "react";
import "./TechnicalAnalysis.css";

import {
    ResponsiveContainer,
    LineChart,
    Line,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    AreaChart,
    Area,
    ReferenceLine
} from "recharts";

const API_URL = "http://127.0.0.1:8000";

function TechnicalAnalysis({ token }) {

    const [ticker, setTicker] = useState("");
    const [period, setPeriod] = useState("1y");
    const [interval, setIntervalValue] = useState("1d");

    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const handleAnalyze = async (e) => {

        e.preventDefault();

        if (!ticker.trim()) {
            setError("Please enter a stock ticker.");
            return;
        }

        setLoading(true);
        setError("");
        setData(null);

        try {

            const encodedTicker = encodeURIComponent(
                ticker.trim().toUpperCase()
            );

            const response = await fetch(
                `${API_URL}/stocks/${encodedTicker}/technical-analysis?period=${period}&interval=${interval}`,
                {
                    method: "GET",
                    headers: token
                        ? {
                            Authorization: `Bearer ${token}`
                        }
                        : {}
                }
            );

            const result = await response.json();

            if (!response.ok) {

                throw new Error(
                    result.detail || "Technical analysis failed."
                );
            }

            setData(result);

        } catch (err) {

            setError(
                err.message || "Unable to connect to the backend."
            );

        } finally {

            setLoading(false);
        }
    };

    const formatPrice = (value) => {

        if (value === undefined || value === null) {
            return "";
        }

        return Number(value).toFixed(2);
    };

    const trendClass = data?.trend
        ?.toLowerCase()
        .replace(/\s+/g, "-");

    return (

        <div className="technical-analysis-page">

            <div className="technical-header">

                <div>

                    <h1>Technical Analysis Agent</h1>

                    <p>
                        Analyze historical stock prices,
                        technical indicators and market trends.
                    </p>

                </div>

            </div>

            <form
                className="technical-search-form"
                onSubmit={handleAnalyze}
            >

                <div className="technical-form-group">

                    <label>Stock Ticker</label>

                    <input
                        type="text"
                        value={ticker}
                        onChange={(e) =>
                            setTicker(e.target.value.toUpperCase())
                        }
                        placeholder="Enter ticker (e.g. AAPL)"
                    />

                </div>

                <div className="technical-form-group">

                    <label>Historical Period</label>

                    <select
                        value={period}
                        onChange={(e) =>
                            setPeriod(e.target.value)
                        }
                    >

                        <option value="1mo">1 Month</option>
                        <option value="3mo">3 Months</option>
                        <option value="6mo">6 Months</option>
                        <option value="1y">1 Year</option>
                        <option value="2y">2 Years</option>
                        <option value="5y">5 Years</option>
                        <option value="10y">10 Years</option>
                        <option value="max">Maximum</option>

                    </select>

                </div>

                <div className="technical-form-group">

                    <label>Interval</label>

                    <select
                        value={interval}
                        onChange={(e) =>
                            setIntervalValue(e.target.value)
                        }
                    >

                        <option value="1d">Daily</option>
                        <option value="1wk">Weekly</option>
                        <option value="1mo">Monthly</option>

                    </select>

                </div>

                <button
                    className="technical-analyze-btn"
                    type="submit"
                    disabled={loading}
                >

                    {loading
                        ? "Analyzing..."
                        : "Run Technical Analysis"}

                </button>

            </form>

            {error && (

                <div className="technical-error">

                    {error}

                </div>

            )}

            {loading && (

                <div className="technical-loading">

                    <div className="technical-spinner"></div>

                    <p>
                        Fetching historical data and calculating
                        indicators...
                    </p>

                </div>

            )}

            {data && (

                <div className="technical-results">

                    {/* Trend Summary */}

                    <div className="technical-trend-card">

                        <div>

                            <h2>{data.ticker}</h2>

                            <p>
                                Latest historical closing price
                            </p>

                            <h1>
                                {formatPrice(data.latest_price)}
                            </h1>

                        </div>

                        <div
                            className={`technical-trend-badge ${trendClass}`}
                        >

                            {data.trend}

                        </div>

                    </div>

                    {/* Indicator Cards */}

                    <div className="technical-indicator-grid">

                        <IndicatorCard
                            title="SMA 20"
                            value={data.sma_20}
                        />

                        <IndicatorCard
                            title="SMA 50"
                            value={data.sma_50}
                        />

                        <IndicatorCard
                            title="EMA 20"
                            value={data.ema_20}
                        />

                        <IndicatorCard
                            title="EMA 50"
                            value={data.ema_50}
                        />

                        <IndicatorCard
                            title="RSI"
                            value={data.rsi}
                        />

                        <IndicatorCard
                            title="MACD"
                            value={data.macd}
                        />

                        <IndicatorCard
                            title="MACD Signal"
                            value={data.macd_signal}
                        />

                        <IndicatorCard
                            title="MACD Histogram"
                            value={data.macd_histogram}
                        />

                        <IndicatorCard
                            title="Historical Volatility"
                            value={`${data.historical_volatility}%`}
                        />

                    </div>

                    {/* Price Chart */}

                    <div className="technical-chart-card">

                        <h2>Historical Price and Moving Averages</h2>

                        <ResponsiveContainer
                            width="100%"
                            height={380}
                        >

                            <LineChart data={data.chart_data}>

                                <CartesianGrid
                                    strokeDasharray="3 3"
                                />

                                <XAxis
                                    dataKey="date"
                                    minTickGap={30}
                                />

                                <YAxis
                                    domain={["auto", "auto"]}
                                />

                                <Tooltip />

                                <Legend />

                                <Line
                                    type="monotone"
                                    dataKey="close"
                                    name="Close"
                                    stroke="#2563eb"
                                    dot={false}
                                    strokeWidth={2}
                                />

                                <Line
                                    type="monotone"
                                    dataKey="sma_20"
                                    name="SMA 20"
                                    stroke="#f59e0b"
                                    dot={false}
                                />

                                <Line
                                    type="monotone"
                                    dataKey="sma_50"
                                    name="SMA 50"
                                    stroke="#16a34a"
                                    dot={false}
                                />

                                <Line
                                    type="monotone"
                                    dataKey="ema_20"
                                    name="EMA 20"
                                    stroke="#9333ea"
                                    dot={false}
                                />

                            </LineChart>

                        </ResponsiveContainer>

                    </div>

                    {/* RSI Chart */}

                    <div className="technical-chart-card">

                        <h2>Relative Strength Index (RSI)</h2>

                        <ResponsiveContainer
                            width="100%"
                            height={300}
                        >

                            <LineChart data={data.chart_data}>

                                <CartesianGrid
                                    strokeDasharray="3 3"
                                />

                                <XAxis
                                    dataKey="date"
                                    minTickGap={30}
                                />

                                <YAxis
                                    domain={[0, 100]}
                                />

                                <Tooltip />

                                <Legend />

                                <ReferenceLine
                                    y={70}
                                    stroke="#ef4444"
                                    strokeDasharray="5 5"
                                    label="Overbought"
                                />

                                <ReferenceLine
                                    y={30}
                                    stroke="#16a34a"
                                    strokeDasharray="5 5"
                                    label="Oversold"
                                />

                                <Line
                                    type="monotone"
                                    dataKey="rsi"
                                    name="RSI"
                                    stroke="#9333ea"
                                    dot={false}
                                    strokeWidth={2}
                                />

                            </LineChart>

                        </ResponsiveContainer>

                    </div>

                    {/* MACD Chart */}

                    <div className="technical-chart-card">

                        <h2>MACD Analysis</h2>

                        <ResponsiveContainer
                            width="100%"
                            height={300}
                        >

                            <LineChart data={data.chart_data}>

                                <CartesianGrid
                                    strokeDasharray="3 3"
                                />

                                <XAxis
                                    dataKey="date"
                                    minTickGap={30}
                                />

                                <YAxis
                                    domain={["auto", "auto"]}
                                />

                                <Tooltip />

                                <Legend />

                                <Line
                                    type="monotone"
                                    dataKey="macd"
                                    name="MACD"
                                    stroke="#2563eb"
                                    dot={false}
                                    strokeWidth={2}
                                />

                                <Line
                                    type="monotone"
                                    dataKey="macd_signal"
                                    name="Signal"
                                    stroke="#f59e0b"
                                    dot={false}
                                    strokeWidth={2}
                                />

                            </LineChart>

                        </ResponsiveContainer>

                    </div>

                    {/* Volatility Chart */}

                    <div className="technical-chart-card">

                        <h2>Historical Volatility</h2>

                        <ResponsiveContainer
                            width="100%"
                            height={300}
                        >

                            <AreaChart data={data.chart_data}>

                                <CartesianGrid
                                    strokeDasharray="3 3"
                                />

                                <XAxis
                                    dataKey="date"
                                    minTickGap={30}
                                />

                                <YAxis
                                    domain={["auto", "auto"]}
                                />

                                <Tooltip />

                                <Legend />

                                <Area
                                    type="monotone"
                                    dataKey="volatility"
                                    name="Annualized Volatility (%)"
                                    stroke="#ea580c"
                                    fill="#fed7aa"
                                />

                            </AreaChart>

                        </ResponsiveContainer>

                    </div>

                    {/* Conditions */}

                    <div className="technical-condition-card">

                        <h2>Detected Technical Conditions</h2>

                        <ul>

                            {data.conditions.map(
                                (condition, index) => (

                                    <li key={index}>

                                        {condition}

                                    </li>

                                )
                            )}

                        </ul>

                    </div>

                    {/* Trend Score */}

                    <div className="technical-condition-card">

                        <h2>Historical Indicator Score</h2>

                        <div className="technical-score-grid">

                            <div>

                                <span>Bullish conditions</span>

                                <strong>
                                    {data.bullish_points}
                                </strong>

                            </div>

                            <div>

                                <span>Bearish conditions</span>

                                <strong>
                                    {data.bearish_points}
                                </strong>

                            </div>

                        </div>

                        <p>
                            This score compares selected historical
                            indicator conditions. It is not a trading
                            recommendation or a probability of future
                            returns.
                        </p>

                    </div>

                    {/* Summary */}

                    <div className="technical-summary-card">

                        <h2>Technical Analysis Report</h2>

                        {data.summary.map(
                            (line, index) => (

                                <p key={index}>
                                    {line}
                                </p>

                            )
                        )}

                    </div>

                    {/* Disclaimer */}

                    <div className="technical-disclaimer">

                        <strong>Disclaimer</strong>

                        <p>
                            Technical indicators describe historical
                            market conditions. They may lag price
                            movements and can produce false signals.
                            This analysis is not a guaranteed
                            prediction of future performance or
                            financial advice.
                        </p>

                    </div>

                </div>

            )}

        </div>

    );
}

function IndicatorCard({ title, value }) {

    return (

        <div className="technical-indicator-card">

            <span>{title}</span>

            <strong>{value}</strong>

        </div>

    );
}

export default TechnicalAnalysis;
