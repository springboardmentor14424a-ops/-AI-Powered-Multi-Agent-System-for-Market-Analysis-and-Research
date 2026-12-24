import React, { useEffect, useMemo, useRef, useState } from "react";
import "./Landing.css";

/*
  Landing page for Market Research AI.

  Props (unchanged):
    onLogin  - called when the user clicks "Log in"
    onSignup - called when the user clicks "Sign up" or "Start Researching"

  The dashboard preview in the hero uses SAMPLE data for a fictional company.
  Its indicators are calculated from one generated price series with the same
  rules the platform's agents use, so every number matches its chart.
*/

/* ---------------------------------------------------------
   SAMPLE DATA FOR THE PREVIEW
   --------------------------------------------------------- */

function mulberry32(seed) {
    let a = seed;

    return function () {
        a |= 0;
        a = (a + 0x6d2b79f5) | 0;
        let t = Math.imul(a ^ (a >>> 15), 1 | a);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

function buildSample(seed) {
    const rand = mulberry32(seed);
    const N = 90;
    const normal = () => (rand() + rand() + rand() + rand() - 2) * 1.7;

    const close = [1000];

    for (let i = 1; i < N; i++) {
        const pullback = -0.0022 * Math.exp(-Math.pow((i - 52) / 6, 2));
        close.push(close[i - 1] * (1 + 0.0021 + pullback + 0.0138 * normal()));
    }

    const sma = (n) =>
        close.map((_, i) =>
            i < n - 1
                ? null
                : close.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n
        );

    const ema = (series, n) => {
        const k = 2 / (n + 1);
        const out = [];

        series.forEach((value, i) =>
            out.push(i === 0 ? value : value * k + out[i - 1] * (1 - k))
        );

        return out;
    };

    const sma20 = sma(20);
    const sma50 = sma(50);

    const ema12 = ema(close, 12);
    const ema26 = ema(close, 26);
    const macd = ema12.map((v, i) => v - ema26[i]);
    const signal = ema(macd, 9);

    // Wilder RSI (14)
    let gain = 0;
    let loss = 0;

    for (let i = 1; i <= 14; i++) {
        const d = close[i] - close[i - 1];
        if (d >= 0) gain += d;
        else loss -= d;
    }

    gain /= 14;
    loss /= 14;

    let rsi = 100 - 100 / (1 + gain / (loss || 1e-9));

    for (let i = 15; i < N; i++) {
        const d = close[i] - close[i - 1];
        gain = (gain * 13 + Math.max(d, 0)) / 14;
        loss = (loss * 13 + Math.max(-d, 0)) / 14;
        rsi = 100 - 100 / (1 + gain / (loss || 1e-9));
    }

    const returns = close.slice(1).map((v, i) => v / close[i] - 1);
    const mean = returns.reduce((a, b) => a + b, 0) / returns.length;
    const sd = Math.sqrt(
        returns.reduce((a, b) => a + (b - mean) ** 2, 0) / (returns.length - 1)
    );

    const volatility = sd * Math.sqrt(252) * 100;

    const sorted = [...returns].sort((a, b) => a - b);
    const var95 = -sorted[Math.floor(0.05 * sorted.length)] * 100;

    let peak = close[0];
    const drawdown = close.map((v) => {
        peak = Math.max(peak, v);
        return v / peak - 1;
    });

    const last = N - 1;

    return {
        N,
        close,
        sma20,
        sma50,
        macd,
        signal,
        drawdown,
        rsi,
        volatility,
        var95,
        maxDrawdown: Math.min(...drawdown) * 100,
        lastClose: close[last],
        change: (close[last] / close[last - 1] - 1) * 100,
        trend: sma20[last] > sma50[last] ? "Uptrend" : "Downtrend",
        macdStatus: macd[last] > signal[last] ? "Bullish" : "Bearish",
        rsiStatus: rsi > 70 ? "Overbought" : rsi < 30 ? "Oversold" : "Neutral"
    };
}

const SAMPLE = buildSample(326);

const SAMPLE_FUNDAMENTAL = {
    year: 2025,
    declineProbability: 31,
    netProfit: 4820,
    profitMargin: 11.8,
    roe: 14.2,
    debtToEquity: 0.62,
    interestCoverage: 8.4
};

const SAMPLE_NEWS = {
    positive: 4,
    negative: 3,
    neutral: 5,
    headlines: [
        {
            title: "Meridian reports higher quarterly revenue on strong order book",
            source: "Sample Wire",
            date: "18 Dec",
            sentiment: "Positive"
        },
        {
            title: "Regulator seeks clarification on subsidiary filing",
            source: "Sample Business Daily",
            date: "16 Dec",
            sentiment: "Negative"
        }
    ]
};

// Same rule as the platform: overall sentiment from the article counts
function overallSentiment({ positive, negative }) {
    if (positive === 0 && negative === 0) return "Neutral";
    if (positive >= 1.5 * negative) return "Positive";
    if (negative >= 1.5 * positive) return "Negative";
    return "Mixed";
}

// Risk score with the platform's weighting (volatility, drawdown, risks)
function riskScore(sample, news) {
    const volatilityPoints = Math.min(sample.volatility / 60, 1) * 30;
    const drawdownPoints = Math.min(Math.abs(sample.maxDrawdown) / 50, 1) * 25;
    const moderateVolatility =
        sample.volatility >= 20 && sample.volatility < 40 ? 4 : 0;
    const issuePoints = Math.min(moderateVolatility + 4 * news.negative, 25);

    const score = Math.round(volatilityPoints + drawdownPoints + issuePoints);

    const level =
        score < 25 ? "Low" : score < 50 ? "Moderate" : score < 75 ? "High" : "Very high";

    return { score, level };
}

const RISK = riskScore(SAMPLE, SAMPLE_NEWS);
const NEWS_OVERALL = overallSentiment(SAMPLE_NEWS);

const fmt = (value, digits = 2) =>
    value.toLocaleString("en-IN", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
    });

/* ---------------------------------------------------------
   PAGE CONTENT
   --------------------------------------------------------- */

const NAV_ITEMS = [
    { id: "home", label: "Home" },
    { id: "features", label: "Features" },
    { id: "how", label: "How it Works" },
    { id: "about", label: "About" }
];

const MODULES = [
    {
        title: "Fundamental Analysis",
        text: "A Logistic Regression model trained on annual financial data estimates the probability that next year's net profit declines, shown beside the company's reported ratios.",
        outputs: "Profit-decline probability, sales, net profit, margins, ROE, debt-to-equity, interest coverage"
    },
    {
        title: "Technical Analysis",
        text: "Indicators are calculated from Yahoo Finance price history, and trend, crossover and momentum conditions are identified with fixed rules.",
        outputs: "SMA and EMA, RSI, MACD, trend, crossovers, historical volatility"
    },
    {
        title: "News and Sentiment",
        text: "Recent headlines are retrieved from Yahoo Finance, grouped by corporate events such as earnings, acquisitions and regulatory actions, and classified as positive, negative or neutral. Conflicting and unconfirmed reports are flagged.",
        outputs: "Headlines with source links and dates, event types, sentiment, official announcements"
    },
    {
        title: "Risk Analysis",
        text: "Measures how the stock has behaved under stress and where the research itself is weak, including disagreements between the other agents.",
        outputs: "Volatility, maximum drawdown, value at risk, financial and sector risks, scenarios, data limitations"
    },
    {
        title: "Supervisor Agent",
        text: "Built on LangGraph. It interprets the request, plans the steps, assigns each agent, validates outputs and retries failures. When data is still missing, it marks that analysis unavailable instead of inventing it.",
        outputs: "Execution plan, task status, retries, conflict detection"
    },
    {
        title: "Research Report",
        text: "Combines every agent's findings into one document and labels each item as fact, calculated metric or AI interpretation.",
        outputs: "PDF and Markdown, source links and timestamps, limitations"
    }
];

const STEPS = [
    {
        title: "Ask",
        text: "Describe the stock and the analyses you want in plain language, or enter a ticker.",
        example: "Analyze Infosys stock and provide its financial performance, technical indicators, and recent news."
    },
    {
        title: "Plan and assign",
        text: "The supervisor works out which analyses are needed and assigns each one to the right agent."
    },
    {
        title: "Validate",
        text: "Every output is checked. Failed steps are retried, and anything still missing is marked unavailable."
    },
    {
        title: "Report",
        text: "Findings, disagreements between agents, sources and limitations come together in one downloadable report."
    }
];

const TAGS = [
    {
        kind: "fact",
        text: "Data taken as retrieved from a named source, such as Yahoo Finance prices and news or the financial dataset."
    },
    {
        kind: "calc",
        text: "Metrics computed by code with fixed formulas, such as indicators, volatility, drawdown and risk scores."
    },
    {
        kind: "ai",
        text: "Output of a machine-learning model, a keyword-based classifier or a template. Useful, but it can be wrong."
    }
];

const REPORT_ROWS = [
    {
        item: "Latest closing price",
        value: fmt(SAMPLE.lastClose),
        kind: "fact",
        source: "Yahoo Finance"
    },
    {
        item: "RSI (14)",
        value: fmt(SAMPLE.rsi, 1),
        kind: "calc",
        source: "Calculated from Yahoo Finance prices"
    },
    {
        item: "Maximum drawdown",
        value: `${fmt(SAMPLE.maxDrawdown, 1)}%`,
        kind: "calc",
        source: "Calculated from Yahoo Finance prices"
    },
    {
        item: "Probability of profit decline",
        value: `${SAMPLE_FUNDAMENTAL.declineProbability}.0%`,
        kind: "ai",
        source: "Logistic Regression model"
    },
    {
        item: "Overall sentiment",
        value: NEWS_OVERALL,
        kind: "ai",
        source: "Keyword-based classifier"
    }
];

const TAG_LABEL = { fact: "FACT", calc: "CALCULATED", ai: "AI INTERPRETATION" };

/* ---------------------------------------------------------
   SMALL PARTS
   --------------------------------------------------------- */

function scrollToId(id) {
    const element = document.getElementById(id);

    if (element) {
        element.scrollIntoView({ behavior: "smooth", block: "start" });
    }
}

function Logo() {
    return (
        <div className="lp-logo">
            <span className="lp-logo-mark" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="15" height="15">
                    <path
                        d="M12 2l2.2 6.3L20.5 10l-6.3 2.2L12 18.5l-2.2-6.3L3.5 10l6.3-1.7z"
                        fill="#ffffff"
                    />
                </svg>
            </span>
            <span className="lp-logo-text">
                Market Research <span className="lp-logo-ai">AI</span>
            </span>
        </div>
    );
}

function Arrow() {
    return (
        <svg className="lp-arrow" viewBox="0 0 16 16" width="15" height="15"
            fill="none" stroke="currentColor" strokeWidth="1.6"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 8h10M9 4l4 4-4 4" />
        </svg>
    );
}

const TAG_SHORT = { fact: "FACT", calc: "CALC", ai: "AI" };

function Tag({ kind, compact = false }) {
    return (
        <span
            className={`lp-tag lp-tag-${kind}`}
            title={compact ? TAG_LABEL[kind] : undefined}
        >
            {compact ? TAG_SHORT[kind] : TAG_LABEL[kind]}
        </span>
    );
}

function Check() {
    return (
        <svg viewBox="0 0 16 16" width="9" height="9" fill="none"
            stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"
            strokeLinejoin="round" aria-hidden="true">
            <path d="M3.5 8.5l3 3 6-7" />
        </svg>
    );
}

/* ---------------------------------------------------------
   DASHBOARD PREVIEW PARTS
   --------------------------------------------------------- */

function PriceChart({ sample }) {
    const W = 360;
    const H = 128;
    const PAD = 8;

    const [hover, setHover] = useState(null);
    const wrapRef = useRef(null);

    const geometry = useMemo(() => {
        const values = [
            ...sample.close,
            ...sample.sma20.filter((v) => v !== null),
            ...sample.sma50.filter((v) => v !== null)
        ];

        const min = Math.min(...values);
        const max = Math.max(...values);

        const x = (i) => (i / (sample.N - 1)) * W;
        const y = (v) => PAD + (1 - (v - min) / (max - min)) * (H - PAD * 2);

        const path = (series) => {
            let d = "";

            series.forEach((v, i) => {
                if (v === null) return;
                d += `${d === "" ? "M" : "L"}${x(i).toFixed(1)} ${y(v).toFixed(1)} `;
            });

            return d.trim();
        };

        return {
            x,
            y,
            close: path(sample.close),
            sma20: path(sample.sma20),
            sma50: path(sample.sma50)
        };
    }, [sample]);

    const index = hover === null ? sample.N - 1 : hover;

    const onMove = (event) => {
        const box = wrapRef.current.getBoundingClientRect();
        const ratio = (event.clientX - box.left) / box.width;
        const next = Math.round(ratio * (sample.N - 1));

        setHover(Math.max(0, Math.min(sample.N - 1, next)));
    };

    const value = (series) =>
        series[index] === null ? "n/a" : fmt(series[index]);

    return (
        <>
            <div className="lp-readout">
                <span className="lp-readout-label">
                    {hover === null ? "Latest" : `Session ${index + 1}`}
                </span>
                <span><i className="lp-key lp-key-close" />Close {value(sample.close)}</span>
                <span><i className="lp-key lp-key-20" />SMA 20 {value(sample.sma20)}</span>
                <span><i className="lp-key lp-key-50" />SMA 50 {value(sample.sma50)}</span>
            </div>

            <div
                className="lp-chart"
                ref={wrapRef}
                onPointerMove={onMove}
                onPointerLeave={() => setHover(null)}
            >
                <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
                    {[0, 0.25, 0.5, 0.75, 1].map((t) => (
                        <line
                            key={t}
                            x1="0" x2={W}
                            y1={PAD + t * (H - PAD * 2)}
                            y2={PAD + t * (H - PAD * 2)}
                            className="lp-grid-line"
                        />
                    ))}

                    <path d={geometry.sma50} className="lp-line lp-line-50" fill="none" />
                    <path d={geometry.sma20} className="lp-line lp-line-20" fill="none" />
                    <path d={geometry.close} className="lp-line lp-line-close"
                        fill="none" pathLength="1" />

                    {hover !== null && (
                        <line
                            x1={geometry.x(index)} x2={geometry.x(index)}
                            y1="0" y2={H}
                            className="lp-cursor"
                        />
                    )}
                </svg>

                <span
                    className="lp-dot"
                    style={{
                        left: `${(index / (sample.N - 1)) * 100}%`,
                        top: `${(geometry.y(sample.close[index]) / H) * 100}%`
                    }}
                />
            </div>
        </>
    );
}

function DrawdownChart({ sample }) {
    const W = 260;
    const H = 52;

    const { area, line } = useMemo(() => {
        const min = Math.min(...sample.drawdown);
        const x = (i) => (i / (sample.N - 1)) * W;
        const y = (v) => 2 + (v / min) * (H - 6);

        const points = sample.drawdown.map(
            (v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`
        );

        return {
            line: `M${points.join(" L")}`,
            area: `M0 2 L${points.join(" L")} L${W} 2 Z`
        };
    }, [sample]);

    return (
        <svg className="lp-drawdown" viewBox={`0 0 ${W} ${H}`}
            preserveAspectRatio="none" aria-hidden="true">
            <line x1="0" x2={W} y1="2" y2="2" className="lp-grid-line" />
            <path d={area} className="lp-dd-area" />
            <path d={line} className="lp-dd-line" fill="none" />
        </svg>
    );
}

const AGENTS = [
    { id: "fundamental", name: "Fundamental Agent", status: "Completed", attempts: "1 attempt" },
    { id: "technical", name: "Technical Agent", status: "Completed", attempts: "1 attempt" },
    { id: "news", name: "News Agent", status: "Completed", attempts: "2 attempts", retried: true },
    { id: "risk", name: "Risk Agent", status: "Completed", attempts: "1 attempt" }
];

function DashboardPreview() {
    const [active, setActive] = useState(null);

    const cardClass = (id) =>
        `lp-card ${active === id ? "is-active" : ""}`;

    const total = SAMPLE_NEWS.positive + SAMPLE_NEWS.negative + SAMPLE_NEWS.neutral;
    const share = (count) => `${(count / total) * 100}%`;

    const rsiPosition = `${Math.max(0, Math.min(100, SAMPLE.rsi))}%`;

    return (
        <figure className="lp-figure">
            <div
                className="lp-app"
                role="img"
                aria-label="Illustrative preview of the Market Research AI dashboard, using sample data for a fictional company"
            >
                {/* top bar mirrors the app's real navigation tabs */}
                <div className="lp-app-bar">
                    <span className="lp-app-brand">
                        <i className="lp-app-mark" />
                        Market Research AI
                    </span>

                    <span className="lp-app-tabs">
                        <span>Dashboard</span>
                        <span>Technical</span>
                        <span>News</span>
                        <span>Risk</span>
                        <span className="is-current">Supervisor</span>
                        <span>Report</span>
                    </span>

                    <span className="lp-sample-label">Sample data</span>
                </div>

                <div className="lp-app-body">
                    {/* ----- supervisor rail ----- */}
                    <aside className="lp-rail">
                        <p className="lp-rail-title">Supervisor</p>
                        <p className="lp-rail-request">
                            Analyze MRDN: fundamentals, technicals, news and risk
                        </p>

                        <ol className="lp-timeline">
                            {AGENTS.map((agent) => (
                                <li
                                    key={agent.id}
                                    className={active === agent.id ? "is-active" : ""}
                                    onMouseEnter={() => setActive(agent.id)}
                                    onMouseLeave={() => setActive(null)}
                                >
                                    <span className="lp-node lp-node-done"><Check /></span>
                                    <span className="lp-timeline-text">
                                        <strong>{agent.name}</strong>
                                        <small>
                                            {agent.status} · {agent.attempts}
                                            {agent.retried && <em> (retried)</em>}
                                        </small>
                                    </span>
                                </li>
                            ))}

                            <li>
                                <span className="lp-node lp-node-done"><Check /></span>
                                <span className="lp-timeline-text">
                                    <strong>Validation</strong>
                                    <small>All outputs passed</small>
                                </span>
                            </li>

                            <li>
                                <span className="lp-node lp-node-done"><Check /></span>
                                <span className="lp-timeline-text">
                                    <strong>Conflict check</strong>
                                    <small>Agents aligned</small>
                                </span>
                            </li>

                            <li
                                className={active === "report" ? "is-active" : ""}
                                onMouseEnter={() => setActive("report")}
                                onMouseLeave={() => setActive(null)}
                            >
                                <span className="lp-node lp-node-done"><Check /></span>
                                <span className="lp-timeline-text">
                                    <strong>Report</strong>
                                    <small>Generated</small>
                                </span>
                            </li>
                        </ol>
                    </aside>

                    {/* ----- main area ----- */}
                    <div className="lp-main">
                        <div className="lp-overview">
                            <div>
                                <p className="lp-company">Meridian Industries</p>
                                <p className="lp-company-meta">
                                    MRDN · NSE · Industrials
                                </p>
                            </div>

                            <div className="lp-price">
                                <strong>{fmt(SAMPLE.lastClose)}</strong>
                                <span className={SAMPLE.change >= 0 ? "is-up" : "is-down"}>
                                    {SAMPLE.change >= 0 ? "+" : ""}
                                    {fmt(SAMPLE.change)}%
                                </span>
                                <small>Last close</small>
                            </div>
                        </div>

                        <div className="lp-cards">
                            {/* technical */}
                            <section
                                className={`${cardClass("technical")} lp-span-2`}
                                onMouseEnter={() => setActive("technical")}
                                onMouseLeave={() => setActive(null)}
                            >
                                <header>
                                    <h4>Technical analysis</h4>
                                    <Tag kind="calc" compact />
                                </header>

                                <PriceChart sample={SAMPLE} />

                                <dl className="lp-stats lp-stats-3">
                                    <div>
                                        <dt>RSI (14)</dt>
                                        <dd>{fmt(SAMPLE.rsi, 1)} <small>{SAMPLE.rsiStatus}</small></dd>
                                        <span className="lp-scale">
                                            <i style={{ left: rsiPosition }} />
                                        </span>
                                    </div>
                                    <div>
                                        <dt>MACD</dt>
                                        <dd className={SAMPLE.macdStatus === "Bullish" ? "is-up" : "is-down"}>
                                            {SAMPLE.macdStatus}
                                        </dd>
                                    </div>
                                    <div>
                                        <dt>Trend</dt>
                                        <dd className={SAMPLE.trend === "Uptrend" ? "is-up" : "is-down"}>
                                            {SAMPLE.trend}
                                        </dd>
                                    </div>
                                </dl>
                            </section>

                            {/* fundamental */}
                            <section
                                className={cardClass("fundamental")}
                                onMouseEnter={() => setActive("fundamental")}
                                onMouseLeave={() => setActive(null)}
                            >
                                <header>
                                    <h4>Fundamental analysis</h4>
                                    <Tag kind="ai" compact />
                                </header>

                                <p className="lp-big">
                                    {SAMPLE_FUNDAMENTAL.declineProbability}
                                    <span>%</span>
                                </p>
                                <p className="lp-caption">Probability of profit decline</p>

                                <span className="lp-track" aria-hidden="true">
                                    <i style={{ width: `${SAMPLE_FUNDAMENTAL.declineProbability}%` }} />
                                </span>

                                <dl className="lp-rows">
                                    <div><dt>Net profit</dt><dd>{fmt(SAMPLE_FUNDAMENTAL.netProfit, 0)}</dd></div>
                                    <div><dt>Profit margin</dt><dd>{fmt(SAMPLE_FUNDAMENTAL.profitMargin, 1)}</dd></div>
                                    <div><dt>ROE</dt><dd>{fmt(SAMPLE_FUNDAMENTAL.roe, 1)}</dd></div>
                                    <div><dt>Debt to equity</dt><dd>{fmt(SAMPLE_FUNDAMENTAL.debtToEquity)}</dd></div>
                                    <div><dt>Interest coverage</dt><dd>{fmt(SAMPLE_FUNDAMENTAL.interestCoverage, 1)}</dd></div>
                                    <div><dt>Financial year</dt><dd>{SAMPLE_FUNDAMENTAL.year}</dd></div>
                                </dl>

                                <p className="lp-model-note">Logistic Regression model</p>
                            </section>

                            {/* news */}
                            <section
                                className={cardClass("news")}
                                onMouseEnter={() => setActive("news")}
                                onMouseLeave={() => setActive(null)}
                            >
                                <header>
                                    <h4>News and sentiment</h4>
                                    <Tag kind="ai" compact />
                                </header>

                                <p className="lp-big lp-big-text">{NEWS_OVERALL}</p>
                                <p className="lp-caption">{total} recent articles</p>

                                <span className="lp-split" aria-hidden="true">
                                    <i className="is-pos" style={{ width: share(SAMPLE_NEWS.positive) }} />
                                    <i className="is-neu" style={{ width: share(SAMPLE_NEWS.neutral) }} />
                                    <i className="is-neg" style={{ width: share(SAMPLE_NEWS.negative) }} />
                                </span>

                                <p className="lp-split-legend">
                                    <span className="is-up">{SAMPLE_NEWS.positive} positive</span>
                                    <span>{SAMPLE_NEWS.neutral} neutral</span>
                                    <span className="is-down">{SAMPLE_NEWS.negative} negative</span>
                                </p>

                                <ul className="lp-headlines">
                                    {SAMPLE_NEWS.headlines.map((item) => (
                                        <li key={item.title}>
                                            <span>{item.title}</span>
                                            <small>
                                                {item.source} · {item.date} ·{" "}
                                                <b className={item.sentiment === "Positive" ? "is-up" : "is-down"}>
                                                    {item.sentiment}
                                                </b>
                                            </small>
                                        </li>
                                    ))}
                                </ul>
                            </section>

                            {/* risk */}
                            {/* <section
                                className={`${cardClass("risk")} lp-span-2 lp-risk`}
                                onMouseEnter={() => setActive("risk")}
                                onMouseLeave={() => setActive(null)}
                            >
                                <header>
                                    <h4>Risk assessment</h4>
                                    <Tag kind="calc" compact />
                                </header>

                                <div className="lp-risk-body">
                                    <div className="lp-score">
                                        <strong>{RISK.score}</strong>
                                        <span>/100</span>
                                        <em>{RISK.level}</em>
                                    </div>

                                    <dl className="lp-rows lp-rows-tight">
                                        <div><dt>Annualized volatility</dt><dd>{fmt(SAMPLE.volatility, 1)}%</dd></div>
                                        <div><dt>Maximum drawdown</dt><dd className="is-down">{fmt(SAMPLE.maxDrawdown, 1)}%</dd></div>
                                        <div><dt>1-day VaR (95%)</dt><dd>{fmt(SAMPLE.var95)}%</dd></div>
                                    </dl>

                                    <div className="lp-dd-wrap">
                                        <p className="lp-caption">Drawdown from peak</p>
                                        <DrawdownChart sample={SAMPLE} />
                                    </div>
                                </div>
                            </section> */}
                        </div>

                        {/* consolidated report */}
                        {/* <div className={`lp-report ${active === "report" ? "is-active" : ""}`}>
                            <div className="lp-report-text">
                                <strong>Research report</strong>
                                <small>9 sections · sources and timestamps · limitations</small>
                            </div>

                            <span className="lp-report-tags">
                                <Tag kind="fact" />
                                <Tag kind="calc" />
                                <Tag kind="ai" />
                            </span>

                            <span className="lp-report-files">
                                <span>PDF</span>
                                <span>Markdown</span>
                            </span>
                        </div> */}
                    </div>
                </div>
            </div>

            <figcaption>
                Illustrative preview. Company and figures are sample data.
            </figcaption>
        </figure>
    );
}

/* ---------------------------------------------------------
   PAGE
   --------------------------------------------------------- */

const Landing = ({ onLogin, onSignup }) => {
    const [scrolled, setScrolled] = useState(false);
    const [menuOpen, setMenuOpen] = useState(false);
    const [current, setCurrent] = useState("home");

    useEffect(() => {
        const onScroll = () => setScrolled(window.scrollY > 8);

        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });

        return () => window.removeEventListener("scroll", onScroll);
    }, []);

    useEffect(() => {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        setCurrent(entry.target.id);
                    }
                });
            },
            { rootMargin: "-40% 0px -55% 0px" }
        );

        NAV_ITEMS.forEach((item) => {
            const element = document.getElementById(item.id);

            if (element) observer.observe(element);
        });

        return () => observer.disconnect();
    }, []);

    const go = (id) => {
        setMenuOpen(false);
        scrollToId(id);
    };

    return (
        <div className="lp">
            {/* ================= HEADER ================= */}
            <header className={`lp-header ${scrolled || menuOpen ? "is-scrolled" : ""}`}>
                <div className="lp-header-inner">
                    <Logo />

                    <nav className="lp-nav" aria-label="Page sections">
                        {NAV_ITEMS.map((item) => (
                            <button
                                key={item.id}
                                className={current === item.id ? "is-current" : ""}
                                aria-current={current === item.id ? "true" : undefined}
                                onClick={() => go(item.id)}
                            >
                                {item.label}
                            </button>
                        ))}
                    </nav>

                    <div className="lp-header-actions">
                        <button className="lp-login" onClick={onLogin}>Log in</button>
                        <button className="lp-signup" onClick={onSignup}>Sign up</button>

                        <button
                            className="lp-menu-toggle"
                            aria-label="Menu"
                            aria-expanded={menuOpen}
                            onClick={() => setMenuOpen((open) => !open)}
                        >
                            <span /><span /><span />
                        </button>
                    </div>
                </div>

                {menuOpen && (
                    <nav className="lp-mobile-menu" aria-label="Mobile page sections">
                        {NAV_ITEMS.map((item) => (
                            <button key={item.id} onClick={() => go(item.id)}>
                                {item.label}
                            </button>
                        ))}

                        <button
                            className="lp-menu-login"
                            onClick={() => {
                                setMenuOpen(false);
                                onLogin();
                            }}
                        >
                            Log in
                        </button>
                    </nav>
                )}
            </header>

            {/* ================= HERO ================= */}
            <section id="home" className="lp-hero">
                <div className="lp-container lp-hero-grid">
                    <div className="lp-hero-copy">
                        
                        <h1 className="lp-title">
                            Smarter Stock Research.
                            <span> One Unified Intelligence.</span>
                        </h1>

                        {/* <p className="lp-subtitle">
                            Analyze fundamentals, technical indicators, market news,
                            and risk through specialized AI agents working together.
                        </p> */}

                        <div className="lp-cta-row">
                            <button className="lp-btn lp-btn-primary" onClick={onSignup}>
                                Start Researching <Arrow />
                            </button>
                            <button className="lp-btn lp-btn-secondary" onClick={() => go("features")}>
                                Explore Platform
                            </button>
                        </div>

                        <dl className="lp-facts">
                            <div>
                                <dt>Markets</dt>
                                <dd>NSE, BSE, NYSE, NASDAQ</dd>
                            </div>
                            <div>
                                <dt>Data</dt>
                                <dd>Yahoo Finance prices and news</dd>
                            </div>
                            <div>
                                <dt>Output</dt>
                                <dd>PDF and Markdown reports</dd>
                            </div>
                        </dl>
                    </div>

                    <DashboardPreview />
                </div>
            </section>

            {/* ================= FEATURES ================= */}
            <section id="features" className="lp-section">
                <div className="lp-container lp-split-layout">
                    <div className="lp-section-head">
                        <p className="lp-label">Platform</p>
                        <h2 className="lp-h2">
                            Specialized agents, coordinated end to end
                        </h2>
                        <p className="lp-lead">
                            Four agents analyze the stock. A supervisor runs the
                            workflow, and a report module puts the findings in one place.
                        </p>
                    </div>

                    <ol className="lp-modules">
                        {MODULES.map((module, index) => (
                            <li key={module.title} className="lp-module">
                                <span className="lp-module-index">
                                    {String(index + 1).padStart(2, "0")}
                                </span>

                                <div>
                                    <h3>{module.title}</h3>
                                    <p>{module.text}</p>
                                    <p className="lp-outputs">
                                        <b>Outputs</b> {module.outputs}
                                    </p>
                                </div>
                            </li>
                        ))}
                    </ol>
                </div>
            </section>

            {/* ================= HOW IT WORKS ================= */}
            <section id="how" className="lp-section lp-section-alt">
                <div className="lp-container">
                    <p className="lp-label">How it Works</p>
                    <h2 className="lp-h2 lp-h2-wide">
                        From a question to a report you can check
                    </h2>

                    <ol className="lp-steps">
                        {STEPS.map((step, index) => (
                            <li key={step.title}>
                                <span className="lp-step-index">
                                    {String(index + 1).padStart(2, "0")}
                                </span>
                                <h3>{step.title}</h3>
                                <p>{step.text}</p>

                                {step.example && (
                                    <blockquote>{step.example}</blockquote>
                                )}
                            </li>
                        ))}
                    </ol>
                </div>
            </section>

            {/* ================= ABOUT ================= */}
            <section id="about" className="lp-section">
                <div className="lp-container lp-about">
                    <div>
                        <p className="lp-label">About</p>
                        <h2 className="lp-h2">Reports you can audit</h2>
                        <p className="lp-lead">
                            Every figure in a report carries a tag, so you can tell
                            what was retrieved, what was calculated, and what a model
                            or classifier inferred.
                        </p>

                        <dl className="lp-legend">
                            {TAGS.map((tag) => (
                                <div key={tag.kind}>
                                    <dt><Tag kind={tag.kind} /></dt>
                                    <dd>{tag.text}</dd>
                                </div>
                            ))}
                        </dl>

                        <p className="lp-built">
                            Built with React, FastAPI and LangGraph. Prices and news
                            come from Yahoo Finance.
                        </p>
                    </div>

                    <div className="lp-excerpt">
                        <p className="lp-excerpt-title">
                            Report excerpt <span>Sample data</span>
                        </p>

                        <div className="lp-table-wrap">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Item</th>
                                        <th>Value</th>
                                        <th>Type</th>
                                        <th>Source</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {REPORT_ROWS.map((row) => (
                                        <tr key={row.item}>
                                            <td>{row.item}</td>
                                            <td className="lp-num">{row.value}</td>
                                            <td><Tag kind={row.kind} /></td>
                                            <td className="lp-source">{row.source}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </section>

            {/* ================= CALL TO ACTION ================= */}
            <section className="lp-closing">
                <div className="lp-container">
                    <div className="lp-closing-panel">
                        <div>
                            <h2>Start with a ticker.</h2>
                            <p>
                                Create an account, then ask about any stock listed
                                on NSE, BSE, NYSE or NASDAQ.
                            </p>
                        </div>

                        <div className="lp-cta-row">
                            <button className="lp-btn lp-btn-primary" onClick={onSignup}>
                                Start Researching <Arrow />
                            </button>
                            <button className="lp-btn lp-btn-secondary" onClick={onLogin}>
                                Log in
                            </button>
                        </div>
                    </div>
                </div>
            </section>

            {/* ================= FOOTER ================= */}
            <footer className="lp-footer">
                <div className="lp-container lp-footer-grid">
                    <div>
                        <Logo />
                        <p>
                            AI-powered multi-agent system for stock market
                            analysis and research.
                        </p>
                    </div>

                    <nav aria-label="Footer">
                        {NAV_ITEMS.map((item) => (
                            <button key={item.id} onClick={() => go(item.id)}>
                                {item.label}
                            </button>
                        ))}
                    </nav>

                    <p className="lp-disclaimer">
                        For research and learning only. Not investment advice.
                    </p>
                </div>
            </footer>
        </div>
    );
};

export default Landing;