import axios from "axios";
import { useState, useEffect } from "react";
import jsPDF from "jspdf";
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  Newspaper,
  ShieldCheck,
  BrainCircuit,
  Search,
  TrendingUp,
  Activity,
  Wallet,
  Clock,
} from "lucide-react";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";

import "./App.css";

const API_URL = "http://127.0.0.1:8000";

const PERIODS = [
  { label: "1M", value: "1mo" },
  { label: "3M", value: "3mo" },
  { label: "6M", value: "6mo" },
  { label: "1Y", value: "1y" },
  { label: "2Y", value: "2y" },
  { label: "5Y", value: "5y" },
];

const formatNumber = (value, decimals = 2) => {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  const number = Number(value);

  return Number.isFinite(number)
    ? number.toFixed(decimals)
    : "N/A";
};

const displayValue = (value) => {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  if (typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
};

function App() {
  const [symbol, setSymbol] = useState("TCS.NS");
  const [token, setToken] = useState(
  localStorage.getItem("stockmind_token") || ""
);
const [savedStocks, setSavedStocks] = useState([]);
const [savedStocksLoading, setSavedStocksLoading] = useState(false);

const [authChecking, setAuthChecking] = useState(true);
const [authMode, setAuthMode] = useState("login");
const [authName, setAuthName] = useState("");
const [authEmail, setAuthEmail] = useState("");
const [authPassword, setAuthPassword] = useState("");
const [authError, setAuthError] = useState("");
const [authLoading, setAuthLoading] = useState(false);
  const [analyzedSymbol, setAnalyzedSymbol] = useState("");

  const [researchData, setResearchData] = useState(null);
  const [newsData, setNewsData] = useState(null);

  const [priceHistory, setPriceHistory] = useState([]);
  const [yearPriceHistory, setYearPriceHistory] = useState([]);
  const [performanceData, setPerformanceData] = useState([]);

  const [period, setPeriod] = useState("1y");

  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [error, setError] = useState("");
  const [activePage, setActivePage] = useState("dashboard");
  const [historyData, setHistoryData] = useState([]);
  const [historySearch, setHistorySearch] = useState("");
  const [historyError, setHistoryError] = useState("");
  useEffect(() => {
  const savedToken = localStorage.getItem("stockmind_token");

  if (!savedToken) {
    setAuthChecking(false);
    return;
  }

  axios
    .get(`${API_URL}/users/me`, {
      headers: {
        Authorization: `Bearer ${savedToken}`,
      },
    })
    .then(() => {
      setToken(savedToken);
    })
    .catch(() => {
      localStorage.removeItem("stockmind_token");
      setToken("");
    })
    .finally(() => {
      setAuthChecking(false);
    });
}, []);

const handleAuth = async (event) => {
  event.preventDefault();
  setAuthError("");
  setAuthLoading(true);

  try {
    if (authMode === "register") {
      await axios.post(`${API_URL}/register`, {
        full_name: authName.trim(),
        email: authEmail.trim(),
        password: authPassword,
      });
    }

    const formData = new URLSearchParams();
    formData.append("username", authEmail.trim());
    formData.append("password", authPassword);

    const response = await axios.post(
      `${API_URL}/login`,
      formData,
      {
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
        },
      }
    );

    const accessToken = response.data.access_token;

    localStorage.setItem("stockmind_token", accessToken);
    setToken(accessToken);
    setAuthPassword("");
  } catch (err) {
    setAuthError(
      err.response?.data?.detail || "Authentication failed."
    );
  } finally {
    setAuthLoading(false);
  }
};

const handleLogout = () => {
  localStorage.removeItem("stockmind_token");
  setToken("");
  setResearchData(null);
  setNewsData(null);
  setHistoryData([]);
  setActivePage("dashboard");
};
  const fetchResearchHistory = async () => {
  setHistoryLoading(true);
  setHistoryError("");

  try {
    const response = await axios.get(`${API_URL}/research-history`, {
  headers: {
    Authorization: `Bearer ${token}`,
  },
});
   setHistoryData(
  Array.isArray(response.data?.history)
    ? response.data.history
    : []
); 
  } catch (err) {
    setHistoryError(
      err.response?.data?.detail || "Unable to load research history."
    );
  } finally {
    setHistoryLoading(false);
  }
};
  useEffect(() => {
  if (token && activePage === "Research History") {
    fetchResearchHistory();
  }
}, [token, activePage]);
  // Sidebar menu
  const menuItems = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Fundamental Analysis", icon: Wallet },
  { name: "Technical Analysis", icon: ChartNoAxesCombined },
  { name: "News Analysis", icon: Newspaper },
  { name: "Risk Analysis", icon: ShieldCheck },
  { name: "AI Research Report", icon: BrainCircuit },
  { name: "Research History", icon: Clock },
  { name: "My Watchlist", icon: Wallet },
];
  // Format historical stock data
  const formatHistory = (rawHistory) => {
    if (!Array.isArray(rawHistory)) {
      return [];
    }

    return rawHistory
      .map((entry) => ({
        date:
          entry.date ||
          entry.Date ||
          entry.datetime ||
          entry.Datetime ||
          "",
        price: Number(entry.close ?? entry.Close),
      }))
      .filter(
        (entry) =>
          entry.date &&
          Number.isFinite(entry.price)
      );
  };

  // Calculate historical returns
  const calculateReturn = (history, months) => {
    if (!history || history.length < 2) {
      return null;
    }

    const latest = history[history.length - 1].price;
    const targetDate = new Date(history[history.length - 1].date);

    targetDate.setMonth(targetDate.getMonth() - months);

    const previous = [...history]
      .reverse()
      .find((item) => new Date(item.date) <= targetDate);

    if (!previous || previous.price === 0) {
      return null;
    }

    return ((latest - previous.price) / previous.price) * 100;
  };

  // Fetch historical stock prices
  const fetchPriceHistory = async (stockSymbol, selectedPeriod) => {
    const response = await axios.get(
      `${API_URL}/stocks/${encodeURIComponent(stockSymbol)}/history`,
      {
        params: {
          period: selectedPeriod,
        },
      }
    );

    const rawHistory =
      response.data?.history ||
      response.data?.data ||
      response.data?.prices ||
      response.data;

    const formattedHistory = formatHistory(rawHistory);

    console.log("HISTORY RESPONSE:", response.data);
    console.log("FORMATTED HISTORY:", formattedHistory);

    setPriceHistory(formattedHistory);

    return formattedHistory;
  };

  // Fetch one-year stock price history
  const fetchYearPriceHistory = async (stockSymbol) => {
    const response = await axios.get(
      `${API_URL}/stocks/${encodeURIComponent(stockSymbol)}/history`,
      {
        params: {
          period: "1y",
        },
      }
    );

    const rawHistory =
      response.data?.history ||
      response.data?.data ||
      response.data?.prices ||
      response.data;

    const formattedHistory = formatHistory(rawHistory);

    setYearPriceHistory(formattedHistory);

    setPerformanceData([
      {
        period: "1 Month",
        value: calculateReturn(formattedHistory, 1),
      },
      {
        period: "3 Months",
        value: calculateReturn(formattedHistory, 3),
      },
      {
        period: "6 Months",
        value: calculateReturn(formattedHistory, 6),
      },
      {
        period: "1 Year",
        value: calculateReturn(formattedHistory, 12),
      },
    ]);

    return formattedHistory;
  };

  // Fetch complete stock research
  const handleResearch = async () => {
    const stockSymbol = symbol.trim();

    if (!stockSymbol) {
      setError("Please enter a stock symbol.");
      return;
    }

    setLoading(true);
    setError("");

    setResearchData(null);
    setNewsData(null);
    setPriceHistory([]);
    setYearPriceHistory([]);
    setPerformanceData([]);
    setAnalyzedSymbol("");

    try {
      const researchResponse = await axios.get(
  `${API_URL}/agents/research/${encodeURIComponent(
    stockSymbol
  )}`,
  {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  }
);

      const report = researchResponse.data;

      setResearchData(report);
      setNewsData(report.news_analysis || null);
      setAnalyzedSymbol(stockSymbol);

      console.log("RESEARCH DATA:", report);
      console.log("NEWS DATA:", report.news_analysis);

      // Fetch historical prices
      try {
        await fetchPriceHistory(stockSymbol, period);
        await fetchYearPriceHistory(stockSymbol);
      } catch (historyError) {
        console.error("Price history error:", historyError);
        setPriceHistory([]);
        setYearPriceHistory([]);
        setPerformanceData([]);
      }
    } catch (err) {
      console.error("Research error:", err);

      setError(
        err.response?.data?.detail ||
        "Unable to fetch stock research. Check whether the backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  // Change historical chart period
  const handlePeriodChange = async (selectedPeriod) => {
    if (!analyzedSymbol) {
      setError("Please analyze a stock first.");
      return;
    }

    setPeriod(selectedPeriod);
    setError("");
    setHistoryLoading(true);

    try {
      await fetchPriceHistory(analyzedSymbol, selectedPeriod);
    } catch (err) {
      console.error("Period change error:", err);

      setPriceHistory([]);

      setError(
        "Unable to load historical prices for this period."
      );
    } finally {
      setHistoryLoading(false);
    }
  };

  // Current and previous stock prices
  const latestPrice =
    priceHistory.length > 0
      ? priceHistory[priceHistory.length - 1].price
      : null;

  const previousPrice =
    priceHistory.length > 1
      ? priceHistory[priceHistory.length - 2].price
      : null;

  const dailyChange =
    latestPrice !== null && previousPrice !== null
      ? latestPrice - previousPrice
      : null;

  const dailyChangePercent =
    dailyChange !== null && previousPrice !== 0
      ? (dailyChange / previousPrice) * 100
      : null;

  // 52-week high and low
  const yearHigh =
    yearPriceHistory.length > 0
      ? Math.max(...yearPriceHistory.map((item) => item.price))
      : null;

  const yearLow =
    yearPriceHistory.length > 0
      ? Math.min(...yearPriceHistory.map((item) => item.price))
      : null;

  // Position within 52-week range
  const yearRangePosition =
    yearHigh !== null &&
      yearLow !== null &&
      yearHigh !== yearLow &&
      latestPrice !== null
      ? Math.max(
        0,
        Math.min(
          100,
          ((latestPrice - yearLow) / (yearHigh - yearLow)) * 100
        )
      )
      : 0;

  const rangeInterpretation =
    yearRangePosition >= 70
      ? "Trading near 52-week high"
      : yearRangePosition <= 30
        ? "Trading near 52-week low"
        : "Trading in the middle of 52-week range";

  // StockMind automated insights
  const stockInsights = [];

  const monthlyReturn = performanceData.find(
    (item) => item.period === "1 Month"
  )?.value;

  const sixMonthReturn = performanceData.find(
    (item) => item.period === "6 Months"
  )?.value;

  const yearlyReturn = performanceData.find(
    (item) => item.period === "1 Year"
  )?.value;

  if (monthlyReturn != null) {
    stockInsights.push({
      type: monthlyReturn >= 0 ? "positive" : "negative",
      text: `Short-term momentum is ${monthlyReturn >= 0 ? "positive" : "negative"
        } (${monthlyReturn.toFixed(2)}% over one month).`,
    });
  }

  if (sixMonthReturn != null) {
    stockInsights.push({
      type: sixMonthReturn >= 0 ? "positive" : "negative",
      text: `Six-month performance is ${sixMonthReturn >= 0 ? "strong" : "weak"
        } at ${sixMonthReturn.toFixed(2)}%.`,
    });
  }

  if (yearlyReturn != null) {
    stockInsights.push({
      type: yearlyReturn >= 0 ? "positive" : "negative",
      text: `One-year performance is ${yearlyReturn >= 0 ? "positive" : "negative"
        } at ${yearlyReturn.toFixed(2)}%.`,
    });
  }

  if (yearPriceHistory.length > 0) {
    stockInsights.push({
      type: "neutral",
      text: rangeInterpretation,
    });
  }

  // Historical stock chart
  const renderPriceChart = () => (
    <div className="result-card">
      <h3>Historical Stock Price</h3>

      <div className="period-buttons">
        {PERIODS.map((item) => (
          <button
            key={item.value}
            className={
              period === item.value
                ? "period-btn active"
                : "period-btn"
            }
            onClick={() => handlePeriodChange(item.value)}
            disabled={historyLoading || !analyzedSymbol}
          >
            {item.label}
          </button>
        ))}
      </div>

      {priceHistory.length > 0 ? (
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={priceHistory}>
            <CartesianGrid strokeDasharray="3 3" />

            <XAxis
              dataKey="date"
              tick={{ fontSize: 12 }}
            />

            <YAxis domain={["auto", "auto"]} />

            <Tooltip
              formatter={(value) => [
                `₹${formatNumber(value)}`,
                "Price",
              ]}
            />

            <Area
              type="monotone"
              dataKey="price"
              stroke="#818cf8"
              fill="#818cf8"
              fillOpacity={0.2}
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      ) : (
        <p>
          {historyLoading
            ? "Loading historical prices..."
            : "Historical price data is not available."}
        </p>
      )}
    </div>
  );

  // Sentiment chart data
  const sentimentData = newsData
    ? [
      {
        name: "Positive",
        value: Number(newsData.positive_articles) || 0,
      },
      {
        name: "Negative",
        value: Number(newsData.negative_articles) || 0,
      },
      {
        name: "Neutral",
        value: Number(newsData.neutral_articles) || 0,
      },
    ]
    : [];

  // Reusable list section
  const renderList = (title, items, emptyMessage) => (
    <div className="result-card">
      <h3>{title}</h3>

      {Array.isArray(items) && items.length > 0 ? (
        <ul>
          {items.map((item, index) => (
            <li key={index}>{displayValue(item)}</li>
          ))}
        </ul>
      ) : (
        <p>{emptyMessage}</p>
      )}
    </div>
  );
const fetchSavedStocks = async () => {
  if (!token) return;

  setSavedStocksLoading(true);

  try {
    const response = await axios.get(
      `${API_URL}/saved-stocks`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    setSavedStocks(response.data.saved_stocks || []);
  } catch (error) {
    console.error("Error fetching saved stocks:", error);
  } finally {
    setSavedStocksLoading(false);
  }
};
  // Dashboard page
  const renderDashboard = () => (
    <>
      <section className="welcome-section">
        <div>
          <h1>Stock Research Dashboard</h1>
          <p>
            Analyze stocks with intelligent multi-agent research.
          </p>
        </div>
      </section>

      <section className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon purple">
            <BrainCircuit />
          </div>
          <p>AI Research Agents</p>
          <h2>4</h2>
          <span>Working together</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon green">
            <TrendingUp />
          </div>
          <p>Analysis Modules</p>
          <h2>4</h2>
          <span>Fundamental, Technical, News & Risk</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon blue">
            <Activity />
          </div>
          <p>Research Engine</p>
          <h2>Active</h2>
          <span>LangGraph Supervisor</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon orange">
            <ShieldCheck />
          </div>
          <p>System Status</p>
          <h2>Online</h2>
          <span>Ready for analysis</span>
        </div>
      </section>

      {researchData && (
        <>
          <section className="overview-cards">
            <div className="overview-card">
              <h3>
                ₹
                {formatNumber(
                  researchData.fundamental_findings?.current_price
                )}
              </h3>
              <p>Current Stock Price</p>
            </div>

            <div className="overview-card">
              <h3>
                {researchData.overall_assessment || "N/A"}
              </h3>
              <p>Overall Assessment</p>
            </div>

            <div className="overview-card">
              <h3>
                {formatNumber(researchData.research_score, 0)}/10
              </h3>
              <p>Research Score</p>
            </div>

            <div className="overview-card">
              <h3>
                {dailyChange !== null
                  ? `₹${formatNumber(dailyChange)}`
                  : "N/A"}
              </h3>
              <p>Daily Price Change</p>
            </div>

            <div className="overview-card">
              <h3>
                {dailyChangePercent !== null
                  ? `${formatNumber(dailyChangePercent)}%`
                  : "N/A"}
              </h3>
              <p>Daily Change (%)</p>
            </div>

            <div className="overview-card">
              <h3>
                {yearHigh !== null
                  ? `₹${formatNumber(yearHigh)}`
                  : "N/A"}
              </h3>
              <p>52-Week High</p>
            </div>

            <div className="overview-card">
              <h3>
                {yearLow !== null
                  ? `₹${formatNumber(yearLow)}`
                  : "N/A"}
              </h3>
              <p>52-Week Low</p>
            </div>

            <div className="overview-card range-card">
              <h3>52-Week Price Range</h3>

              <div className="range-track">
                <div
                  className="range-fill"
                  style={{ width: `${yearRangePosition}%` }}
                />
                <div
                  className="range-marker"
                  style={{ left: `${yearRangePosition}%` }}
                />
              </div>

              <div className="range-labels">
                <span>₹{formatNumber(yearLow)}</span>
                <span>₹{formatNumber(yearHigh)}</span>
              </div>

              <p>
                Current price is at {yearRangePosition.toFixed(1)}% of
                the yearly range.
              </p>

              <p className="range-interpretation">
                {rangeInterpretation}
              </p>
            </div>
          </section>

          <div className="result-card">
            <h2>Latest Research Overview</h2>

            <div className="result-header">
              <div>
                <h3>{researchData.company_name}</h3>
                <p>{researchData.symbol}</p>
              </div>

              <div className="assessment">
                <span>Overall Assessment</span>
                <h2>
                  {researchData.overall_assessment || "N/A"}
                </h2>
              </div>
            </div>

            <h3>
              Research Score:{" "}
              {formatNumber(researchData.research_score, 0)} / 10
            </h3>

            <p>
              {researchData.executive_summary ||
                "No executive summary available."}
            </p>
          </div>

          {renderPriceChart()}

          <section className="insights-section">
            <div className="insights-heading">
              <h2>StockMind Insights</h2>
              <span>Automated Analysis</span>
            </div>

            <p className="section-subtitle">
              Key observations based on historical stock performance
            </p>

            <div className="insights-list">
              {stockInsights.length > 0 ? (
                stockInsights.map((insight, index) => (
                  <div
                    className={`insight-card ${insight.type}`}
                    key={index}
                  >
                    <span className="insight-indicator">
                      {insight.type === "positive"
                        ? "↑"
                        : insight.type === "negative"
                          ? "↓"
                          : "●"}
                    </span>

                    <p>{insight.text}</p>
                  </div>
                ))
              ) : (
                <p>Insights will appear after historical data loads.</p>
              )}
            </div>
          </section>

          <section className="performance-section">
            <h2>Stock Price Performance</h2>

            <p className="section-subtitle">
              Historical returns based on closing prices
            </p>

            <div className="performance-grid">
              {performanceData.map((item) => (
                <div
                  className="performance-card"
                  key={item.period}
                >
                  <p>{item.period}</p>

                  <h3
                    className={
                      item.value === null
                        ? ""
                        : item.value >= 0
                          ? "positive-value"
                          : "negative-value"
                    }
                  >
                    {item.value !== null
                      ? `${item.value >= 0 ? "+" : ""
                      }${item.value.toFixed(2)}%`
                      : "N/A"}
                  </h3>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      <section className="research-section">
        <div className="section-heading">
          <h2>Multi-Agent Research Workflow</h2>
          <span>AI Analysis Pipeline</span>
        </div>

        <div className="agent-grid">
          {[
            [
              "Fundamental Agent",
              "Financial health and company metrics",
            ],
            [
              "Technical Agent",
              "Indicators, trends and price patterns",
            ],
            [
              "News Agent",
              "News sentiment and corporate events",
            ],
            [
              "Risk Agent",
              "Volatility and investment risk metrics",
            ],
          ].map(([name, description], index) => (
            <div className="agent-card" key={name}>
              <div className="agent-number">0{index + 1}</div>

              <h3>{name}</h3>
              <p>{description}</p>

              <span className="agent-status">● Ready</span>
            </div>
          ))}
        </div>
      </section>
    </>
  );
const renderSavedStocks = () => (
  <section className="research-section">
    <div className="section-heading">
      <h2>Saved Stocks</h2>
      <span>{savedStocks.length} stocks saved</span>
    </div>

    {savedStocksLoading ? (
      <p>Loading saved stocks...</p>
    ) : savedStocks.length === 0 ? (
      <p>No saved stocks yet. Save a stock to see it here.</p>
    ) : (
      <div className="agent-grid">
        {savedStocks.map((stock) => (
          <div className="agent-card" key={stock.id}>
            <h3>{stock.symbol}</h3>

            <button
              type="button"
              onClick={() => {
                setSymbol(stock.symbol);
                setActivePage("dashboard");
              }}
            >
              Analyze Stock
            </button>

            <button
              type="button"
              onClick={async () => {
                try {
                  await axios.delete(
                    `${API_URL}/saved-stocks/${stock.id}`,
                    {
                      headers: {
                        Authorization: `Bearer ${token}`,
                      },
                    }
                  );

                  await fetchSavedStocks();
                } catch (error) {
                  alert("Unable to remove saved stock.");
                }
              }}
            >
              Remove
            </button>
          </div>
        ))}
      </div>
    )}
  </section>
);
  // Fundamental Analysis page
  const renderFundamentalAnalysis = () => {
  const summary = researchData?.fundamental_findings;
  const data = researchData?.fundamental_analysis?.data;

  if (!summary) {
    return (
      <div className="result-card">
        <h3>Fundamental Analysis</h3>
        <p>Please analyze a stock first.</p>
      </div>
    );
  }

  const metrics = [
    ["Market Capitalization", data?.market_cap, "currency"],
    ["P/E Ratio", data?.pe_ratio, "number"],
    ["Forward P/E", data?.forward_pe, "number"],
    ["Price to Book", data?.price_to_book, "number"],
    ["EPS", data?.eps, "currency"],
    ["Return on Equity", data?.return_on_equity, "percent"],
    ["Return on Assets", data?.return_on_assets, "percent"],
    ["Profit Margin", data?.profit_margin, "percent"],
    ["Operating Margin", data?.operating_margin, "percent"],
    ["Gross Margin", data?.gross_margin, "percent"],
    ["Revenue Growth", data?.revenue_growth, "percent"],
    ["Earnings Growth", data?.earnings_growth, "percent"],
    ["Debt to Equity", data?.debt_to_equity, "number"],
    ["Current Ratio", data?.current_ratio, "number"],
    ["Dividend Yield", data?.dividend_yield, "number"],
    ["Free Cash Flow", data?.free_cash_flow, "currency"],
    ["Total Cash", data?.total_cash, "currency"],
    ["Total Debt", data?.total_debt, "currency"],
  ];

  const formatMetric = (value, type) => {
    if (value === null || value === undefined) return "N/A";

    if (type === "currency") {
  if (Math.abs(value) >= 10000000) {
    return `₹${(value / 10000000).toLocaleString("en-IN", {
      maximumFractionDigits: 2,
    })} Cr`;
  }

  return `₹${formatNumber(value)}`;
}

    if (type === "percent") {
      return `${(value * 100).toFixed(2)}%`;
    }

    return formatNumber(value);
  };

  const score = Number(summary.score);
  const maximumScore = Number(summary.maximum_score);

  const scorePercentage =
    Number.isFinite(score) &&
    Number.isFinite(maximumScore) &&
    maximumScore > 0
      ? Math.max(0, Math.min(100, (score / maximumScore) * 100))
      : 0;

  const health = summary.financial_health || "N/A";

  const getHealthClass = (value) => {
    const status = String(value).toLowerCase();

    if (status.includes("strong") || status.includes("good")) {
      return "health-good";
    }

    if (status.includes("moderate") || status.includes("average")) {
      return "health-moderate";
    }

    if (status.includes("weak") || status.includes("poor")) {
      return "health-poor";
    }

    return "health-neutral";
  };

  const metricGroups = [
    {
      title: "Company Valuation",
      description: "Measures how the market values the company.",
      items: metrics.slice(0, 5),
    },
    {
      title: "Profitability",
      description: "Evaluates the company's ability to generate profits.",
      items: metrics.slice(5, 10),
    },
    {
      title: "Business Growth",
      description: "Measures revenue and earnings growth.",
      items: metrics.slice(10, 12),
    },
    {
      title: "Financial Position",
      description: "Evaluates liquidity, debt and cash position.",
      items: metrics.slice(12),
    },
  ];

  return (
    <section className="fundamental-dashboard">

      <h1>Fundamental Analysis</h1>

      <p>
        Financial health and key financial indicators of{" "}
        {data?.company_name || analyzedSymbol}.
      </p>

      {/* Financial Health Overview */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>
            <span className={`health-badge ${getHealthClass(health)}`}>
              {health}
            </span>
          </h3>
          <p>Financial Health</p>
        </div>

        <div className="overview-card">
          <h3>
            {summary.score ?? "N/A"} / {summary.maximum_score ?? "N/A"}
          </h3>
          <p>Financial Health Score</p>
        </div>

        <div className="overview-card">
          <h3>₹{formatNumber(data?.current_price)}</h3>
          <p>Current Stock Price</p>
        </div>

      </div>

      {/* Financial Health Score Progress */}
      <div className="result-card">
        <h2>Financial Health Score</h2>

        <div className="score-header">
          <span>Overall Financial Strength</span>

          <strong>
            {Number.isFinite(score) && Number.isFinite(maximumScore)
              ? `${scorePercentage.toFixed(1)}%`
              : "N/A"}
          </strong>
        </div>

        <div className="score-track">
          <div
            className="score-fill"
            style={{ width: `${scorePercentage}%` }}
          />
        </div>

        <p>
          This score summarizes the company's financial health
          based on the available fundamental indicators.
        </p>
      </div>

      {/* Company Overview */}
      <div className="result-card">
        <h2>Company Overview</h2>

        <div className="overview-cards">

          <div className="overview-card">
            <h3>{data?.company_name || "N/A"}</h3>
            <p>Company Name</p>
          </div>

          <div className="overview-card">
            <h3>{data?.sector || "N/A"}</h3>
            <p>Sector</p>
          </div>

          <div className="overview-card">
            <h3>{data?.industry || "N/A"}</h3>
            <p>Industry</p>
          </div>

        </div>
      </div>

      {/* Categorized Financial Metrics */}
      {metricGroups.map((group) => (
        <div className="result-card" key={group.title}>

          <h2>{group.title}</h2>

          <p>{group.description}</p>

          <div className="overview-cards">

            {group.items.map(([label, value, type]) => (
              <div className="overview-card" key={label}>
                <h3>{formatMetric(value, type)}</h3>
                <p>{label}</p>
              </div>
            ))}

          </div>
        </div>
      ))}

      {/* Fundamental Analysis Disclaimer */}
      <div className="result-card">
        <h2>Fundamental Analysis Summary</h2>

        <p>
          Fundamental analysis evaluates a company's financial
          performance, profitability, valuation, growth and
          financial position.
        </p>

        <p>
          These metrics are based on available financial data
          and should be considered alongside technical,
          news and risk analysis.
        </p>
      </div>

    </section>
  );
};

  // Technical Analysis page
  const renderTechnicalAnalysis = () => {
  const summary = researchData?.technical_findings;
  const data = researchData?.technical_analysis;

  if (!summary) {
    return (
      <div className="result-card">
        <h3>Technical Analysis</h3>
        <p>Please analyze a stock first.</p>
      </div>
    );
  }

  const indicators = [
    ["Latest Price", data?.latest_price, "₹"],
    ["SMA 20", data?.moving_averages?.sma_20, "₹"],
    ["SMA 50", data?.moving_averages?.sma_50, "₹"],
    ["EMA 12", data?.moving_averages?.ema_12, "₹"],
    ["EMA 26", data?.moving_averages?.ema_26, "₹"],
    ["RSI", data?.rsi, ""],
    ["MACD", data?.macd, ""],
    ["MACD Signal", data?.macd_signal, ""],
    ["MACD Histogram", data?.macd_histogram, ""],
    ["ADX", data?.adx, ""],
    ["Positive DI (+DI)", data?.plus_di, ""],
    ["Negative DI (-DI)", data?.minus_di, ""],
    ["Bollinger Upper", data?.bollinger_bands?.upper, "₹"],
    ["Bollinger Lower", data?.bollinger_bands?.lower, "₹"],
    ["Support", data?.support, "₹"],
    ["Resistance", data?.resistance, "₹"],
    ["Historical Volatility", data?.historical_volatility, "%"],
  ];

  const formatIndicator = (value, prefix = "") => {
    if (value === null || value === undefined) return "N/A";
    return prefix === "%"
  ? `${formatNumber(value)}%`
  : `${prefix}${formatNumber(value)}`;

  };

  // Trading Signal
  const tradingSignal =
    summary.signal || summary.overall_signal || "N/A";

  const signalClass = String(tradingSignal)
    .toLowerCase()
    .includes("buy")
    ? "technical-positive"
    : String(tradingSignal)
        .toLowerCase()
        .includes("sell")
      ? "technical-negative"
      : "technical-neutral";

  // RSI Interpretation
  const rsi = Number(data?.rsi ?? summary.rsi);

  let rsiStatus = "N/A";
  let rsiClass = "technical-neutral";

  if (Number.isFinite(rsi)) {
    if (rsi >= 70) {
      rsiStatus = "Overbought";
      rsiClass = "technical-negative";
    } else if (rsi <= 30) {
      rsiStatus = "Oversold";
      rsiClass = "technical-positive";
    } else {
      rsiStatus = "Neutral";
      rsiClass = "technical-neutral";
    }
  }

  // Moving Average Comparison
  const sma20 = Number(data?.moving_averages?.sma_20);
  const sma50 = Number(data?.moving_averages?.sma_50);

  let movingAverageSignal = "N/A";
  let movingAverageClass = "technical-neutral";

  if (Number.isFinite(sma20) && Number.isFinite(sma50)) {
    if (sma20 > sma50) {
      movingAverageSignal = "Bullish Alignment";
      movingAverageClass = "technical-positive";
    } else if (sma20 < sma50) {
      movingAverageSignal = "Bearish Alignment";
      movingAverageClass = "technical-negative";
    } else {
      movingAverageSignal = "Neutral Alignment";
    }
  }

  // MACD Interpretation
  const macdHistogram = Number(data?.macd_histogram);

  let macdStatus = "N/A";
  let macdClass = "technical-neutral";

  if (
    data?.macd_histogram !== null &&
    data?.macd_histogram !== undefined &&
    Number.isFinite(macdHistogram)
  ) {
    if (macdHistogram > 0) {
      macdStatus = "Positive Momentum";
      macdClass = "technical-positive";
    } else if (macdHistogram < 0) {
      macdStatus = "Negative Momentum";
      macdClass = "technical-negative";
    } else {
      macdStatus = "Neutral Momentum";
    }
  }

  // ADX Trend Strength
  const adx = Number(data?.adx);

  let adxStatus = "N/A";

  if (Number.isFinite(adx)) {
    if (adx >= 25) {
      adxStatus = "Strong Trend";
    } else {
      adxStatus = "Weak Trend";
    }
  }

  return (
    <section className="technical-dashboard">

      <h1>Technical Analysis</h1>

      <p>
        Technical indicators, market trends and historical
        price movements.
      </p>

      {/* Technical Overview */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>
            <span className={`technical-badge ${signalClass}`}>
              {tradingSignal}
            </span>
          </h3>
          <p>Trading Signal</p>
        </div>

        <div className="overview-card">
          <h3>{summary.trend || "N/A"}</h3>
          <p>Market Trend</p>
        </div>

        <div className="overview-card">
          <h3>{formatIndicator(data?.latest_price, "₹")}</h3>
          <p>Latest Stock Price</p>
        </div>

        <div className="overview-card">
          <h3>{formatNumber(data?.rsi ?? summary.rsi)}</h3>
          <p>Relative Strength Index</p>
        </div>

      </div>

      {/* Technical Signal Interpretation */}
      <div className="result-card">

        <h2>Technical Signal Interpretation</h2>

        <div className="overview-cards">

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${rsiClass}`}>
                {rsiStatus}
              </span>
            </h3>
            <p>RSI Interpretation</p>
          </div>

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${movingAverageClass}`}>
                {movingAverageSignal}
              </span>
            </h3>
            <p>Moving Average Signal</p>
          </div>

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${macdClass}`}>
                {macdStatus}
              </span>
            </h3>
            <p>MACD Momentum</p>
          </div>

          <div className="overview-card">
            <h3>
  <span className={`technical-badge ${
    adxStatus === "Strong Trend"
      ? "technical-positive"
      : adxStatus === "Weak Trend"
        ? "technical-neutral"
        : "technical-neutral"
  }`}>
    {adxStatus}
  </span>
</h3>
            <p>ADX Trend Strength</p>
          </div>

        </div>
      </div>

      {/* Moving Averages */}
      <div className="result-card">

        <h2>Moving Averages</h2>

        <p>
          Moving averages help identify market direction
          and potential trend changes.
        </p>

        <div className="overview-cards">

          {indicators.slice(1, 5).map(([label, value, prefix]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value, prefix)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Momentum Indicators */}
      <div className="result-card">

        <h2>Momentum Indicators</h2>

        <p>
          Momentum indicators evaluate buying pressure,
          selling pressure and market strength.
        </p>

        <div className="overview-cards">

          {indicators.slice(5, 12).map(([label, value]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Price Levels and Volatility */}
      <div className="result-card">

        <h2>Price Levels & Volatility</h2>

        <p>
          Important price levels and volatility measurements
          used to evaluate market behaviour.
        </p>

        <div className="overview-cards">

          {indicators.slice(12).map(([label, value, prefix]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value, prefix)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Technical Analysis Details */}
      <div className="result-card">

        <h2>Technical Analysis Details</h2>

        {Object.entries(summary).map(([key, value]) => (
          <p key={key}>
            <strong>
              {key.replace(/_/g, " ").toUpperCase()}:
            </strong>{" "}
            {displayValue(value)}
          </p>
        ))}

      </div>

      {/* Historical Price Chart */}
      <div className="result-card">
        <h2>Historical Price Chart</h2>
        {renderPriceChart()}
      </div>

    </section>
  );
};
  // News Analysis page
  const renderNewsAnalysis = () => {
    if (!newsData) {
      return (
        <section className="news-dashboard">
          <h1>News Analysis Dashboard</h1>
          <div className="result-card">
            <p>Please analyze a stock first to view its news analysis.</p>
          </div>
        </section>
      );
    }

    const sentimentCards = [
      {
        label: "Positive News",
        value: newsData.positive_articles ?? 0,
      },
      {
        label: "Negative News",
        value: newsData.negative_articles ?? 0,
      },
      {
        label: "Neutral News",
        value: newsData.neutral_articles ?? 0,
      },
      {
        label: "Relevant Articles",
        value: newsData.total_articles ?? 0,
      },
    ];

    return (
      <section className="news-dashboard">
        <h1>News Analysis Dashboard</h1>

        <p>
          Company-focused news monitoring and AI-powered sentiment analysis.
        </p>

        {/* Company News Summary */}
        <div className="result-card">
          <h2>
            {newsData.company_name} ({newsData.symbol})
          </h2>

          <h3>
            Overall Sentiment: {newsData.overall_sentiment || "N/A"}
          </h3>

          <p>{newsData.sentiment_explanation}</p>
        </div>

        {/* Sentiment Overview */}
        <div className="overview-cards">
          {sentimentCards.map((item) => (
            <div className="overview-card" key={item.label}>
              <h3>{item.value}</h3>
              <p>{item.label}</p>
            </div>
          ))}
        </div>

        {/* Advanced News Impact Overview */}
        <div className="result-card">
          <h2>News Impact Assessment</h2>

          <div className="overview-cards">
            <div className="overview-card">
              <h3>{newsData.overall_news_impact || "N/A"}</h3>
              <p>Overall News Impact</p>
            </div>

            <div className="overview-card">
              <h3>
                {newsData.average_importance_score ?? 0}/10
              </h3>
              <p>Average Importance Score</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.high_impact_articles ?? 0}</h3>
              <p>High Impact Articles</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.medium_impact_articles ?? 0}</h3>
              <p>Medium Impact Articles</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.low_impact_articles ?? 0}</h3>
              <p>Low Impact Articles</p>
            </div>
          </div>
        </div>

        {/* News Research Quality */}
        <div className="result-card">
          <h2>News Research Quality</h2>

          <div className="overview-cards">
            <div className="overview-card">
              <h3>{newsData.rejected_unrelated_articles ?? 0}</h3>
              <p>Unrelated Articles Filtered</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.conflicting_reports ? "Yes" : "No"}</h3>
              <p>Conflicting Reports</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.analysis_method ? "Active" : "N/A"}</h3>
              <p>Analysis Method</p>
            </div>
          </div>

          <p>
            <strong>Method:</strong>{" "}
            {newsData.analysis_method || "Not available"}
          </p>
        </div>
        {/* News Source Transparency */}
    <div className="result-card">
      <h2>News Source Transparency</h2>

      <div className="overview-cards">
        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.source || "N/A"}
          </h3>
          <p>News Source</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.provider || "N/A"}
          </h3>
          <p>Data Provider</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.articles_with_source_links ?? 0}
          </h3>
          <p>Articles With Source Links</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.total_articles ?? 0}
          </h3>
          <p>Total Retrieved Articles</p>
        </div>
      </div>

      <p>
        <strong>Retrieved At:</strong>{" "}
        {researchData?.news_source_transparency?.retrieved_at || "Unavailable"}
      </p>
    </div>
        {/* Sentiment Distribution */}
        <div className="result-card">
          <h2>Sentiment Distribution</h2>

          <ResponsiveContainer width="100%" height={300}>
  <PieChart>
    <Pie
      data={sentimentData.filter((item) => item.value > 0)}
      dataKey="value"
      nameKey="name"
      cx="50%"
      cy="50%"
      outerRadius={90}
      label={({ name, value }) => `${name}: ${value}`}
      labelLine
    >
      <Cell fill="#22c55e" />
      <Cell fill="#ef4444" />
      <Cell fill="#eab308" />
    </Pie>

    <Tooltip />
    <Legend />
  </PieChart>
</ResponsiveContainer>
        </div>

        {/* Latest Company News */}
        <h2>Latest Company News</h2>

        {newsData.articles?.length > 0 ? (
          newsData.articles.map((article, index) => (
            <div
              className="result-card news-article-card"
              key={article.url || index}
            >
              <div className="news-card-header">
                <span className="news-number">
                  ARTICLE {index + 1}
                </span>

                <span
                  className={`sentiment-badge ${
                    article.sentiment?.toLowerCase() || "neutral"
                  }`}
                >
                  {article.sentiment || "Neutral"}
                </span>
              </div>

              <h3>{article.title}</h3>

              <p className="news-publisher">
                📰 {article.publisher || "Unknown publisher"}
              </p>

              <p className="news-date">
                📅 {article.published_date || "Date unavailable"}
              </p>

              <p className="news-summary">
                {article.summary || "No summary available."}
              </p>

              {/* Advanced News Intelligence */}
              <div className="result-card">
                <h4>AI News Intelligence</h4>

                <p>
                 <strong>Business Impact:</strong>{" "}
<span
  className={`impact-badge ${
    (article.business_impact || "low").toLowerCase()
  }`}
>
  {article.business_impact || "N/A"}
</span>
                </p>

                <p>
                  <strong>Potential Stock Impact:</strong>{" "}
<span
  className={`stock-impact-badge ${
    (article.potential_stock_impact || "uncertain")
      .toLowerCase()
      .replace(/\s+/g, "-")
  }`}
>
  {article.potential_stock_impact || "N/A"}
</span>
                </p>

                <p>
                  <strong>Importance Score:</strong>{" "}
                  {article.importance_score ?? 0}/10
                </p>

                <p>
                  <strong>Publisher Assessment:</strong>{" "}
                  {article.credibility || "N/A"}
                </p>
              </div>

              {/* Corporate Events */}
              <div className="corporate-events">
                <strong>Corporate Events:</strong>

                {article.corporate_events?.length > 0 ? (
                  article.corporate_events.map((event, i) => (
                    <span className="event-tag" key={i}>
                      {String(event).replace(/&#x([0-9a-fA-F]+);/g, (_, code) =>
  String.fromCharCode(parseInt(code, 16))
)}
                    </span>
                  ))
                ) : (
                  <span>None</span>
                )}
              </div>

              <p>
                <strong>Company Relevance:</strong>{" "}
                {article.relevance_verified
                  ? "Verified"
                  : "Not verified"}
              </p>

              {article.url && (
                <a
                  href={article.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="news-link"
                >
                  Read Full Article ↗
                </a>
              )}
            </div>
          ))
        ) : (
          <div className="result-card">
            <p>No relevant news articles found.</p>
          </div>
        )}
      </section>
    );
  };

  // Risk Analysis page
  const renderRiskAnalysis = () => {
  const data = researchData?.risk_analysis || researchData?.risk_findings;
    if (!data) {
      return (
        <div className="result-card">
          <h3>Risk Analysis</h3>
          <p>Please analyze a stock first.</p>
        </div>
      );
    }
    const riskLevel = (data.risk_level || "Unknown").toLowerCase();

const riskBadgeClass =
  riskLevel.includes("low")
    ? "risk-low"
    : riskLevel.includes("medium") || riskLevel.includes("moderate")
    ? "risk-medium"
    : riskLevel.includes("high")
    ? "risk-high"
    : "risk-neutral";
    const volatility = Number(data.annualized_volatility);

const volatilityStatus =
  volatility < 20
    ? "Low Volatility"
    : volatility < 35
    ? "Moderate Volatility"
    : "High Volatility";

const volatilityClass =
  volatility < 20
    ? "risk-low"
    : volatility < 35
    ? "risk-medium"
    : "risk-high";
    const riskMetrics = [
      {
        title: "Annualized Volatility",
        value: `${formatNumber(data.annualized_volatility)}%`,
        description: "Measures how much the stock price fluctuates.",
      },
      {
        title: "Maximum Drawdown",
        value: `${formatNumber(data.maximum_drawdown)}%`,
        description: "Largest historical peak-to-trough decline.",
      },
      {
        title: "Value at Risk (95%)",
        value: `${formatNumber(data.value_at_risk_95)}%`,
        description: "Estimated daily loss threshold at 95% confidence.",
      },
      {
        title: "Conditional VaR (95%)",
        value: `${formatNumber(data.conditional_value_at_risk_95)}%`,
        description: "Average loss in the worst 5% of outcomes.",
      },
      {
        title: "Downside Deviation",
        value: `${formatNumber(data.downside_deviation)}%`,
        description: "Measures volatility from negative returns.",
      },
      {
        title: "Sharpe Ratio",
        value: formatNumber(data.sharpe_ratio),
        description: "Measures return relative to total risk.",
      },
    ];

    return (
      <section>
        <h1>Risk Analysis</h1>

        <p>
          Advanced evaluation of stock volatility, potential losses,
          downside risk and risk-adjusted performance.
        </p>

        {/* Risk Overview */}
        <div className="overview-cards">
          <div className="overview-card">
            <h3>
  <span className={`risk-badge ${riskBadgeClass}`}>
    {data.risk_level || "N/A"}
  </span>
</h3>
<p>Overall Risk Level</p>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.annualized_volatility)}%</h3>
<p>Annualized Volatility</p>

<span className={`risk-badge ${volatilityClass}`}>
  {volatilityStatus}
</span>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.maximum_drawdown)}%</h3>
<p>Maximum Drawdown</p>

<span className={`risk-badge ${
  data.maximum_drawdown < 20
    ? "risk-low"
    : data.maximum_drawdown < 40
    ? "risk-medium"
    : "risk-high"
}`}>
  {data.maximum_drawdown < 20
    ? "Lower Drawdown"
    : data.maximum_drawdown < 40
    ? "Moderate Drawdown"
    : "High Drawdown"}
</span>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.sharpe_ratio)}</h3>
<p>Sharpe Ratio</p>

<span className={`risk-badge ${
  data.sharpe_ratio > 1
    ? "risk-low"
    : data.sharpe_ratio >= 0
    ? "risk-medium"
    : "risk-high"
}`}>
  {data.sharpe_ratio > 1
    ? "Good Risk-Adjusted Return"
    : data.sharpe_ratio >= 0
    ? "Moderate Risk-Adjusted Return"
    : "Negative Risk-Adjusted Return"}
</span>
          </div>
        </div>
        {/* Risk Insights */}
<div className="result-card">
  <h2>Risk Insights</h2>

  <p>
    <strong>Overall Assessment:</strong>{" "}
    {data.risk_level} historical risk based on price volatility
    and downside performance.
  </p>

  <p>
    <strong>Volatility:</strong>{" "}
    {volatilityStatus} at {formatNumber(data.annualized_volatility)}%.
  </p>

  <p>
    <strong>Maximum Drawdown:</strong>{" "}
    {formatNumber(data.maximum_drawdown)}% historical decline.
  </p>

  <p>
    <strong>Sharpe Ratio:</strong>{" "}
    {data.sharpe_ratio < 0
      ? "Negative risk-adjusted historical returns."
      : "Non-negative risk-adjusted historical returns."}
  </p>

  <p>
    <strong>VaR (95%):</strong>{" "}
    Estimated daily loss threshold of{" "}
    {formatNumber(Math.abs(data.value_at_risk_95))}%.
  </p>

  <small>
    These insights are based on historical data and are not predictions
    of future stock performance.
  </small>
</div>
        {/* Risk Assessment */}
        <div className="result-card">
          <h2>Risk Assessment</h2>

          <h3>{data.risk_level || "N/A"} Historical Risk</h3>

          <p>{data.risk_summary || "No risk summary available."}</p>

          <p>
            This assessment is based on historical stock price
            behaviour and statistical risk measurements.
          </p>
        </div>

        {/* Detailed Risk Metrics */}
        <div className="result-card">
          <h2>Detailed Risk Metrics</h2>

          <div className="overview-cards">
            {riskMetrics.map((metric) => (
              <div className="overview-card" key={metric.title}>
                <h3>{metric.value}</h3>
                <p>{metric.title}</p>
                <small>{metric.description}</small>
              </div>
            ))}
          </div>
        </div>

        {/* Understanding Risk */}
        <div className="result-card">
          <h2>Understanding the Risk</h2>

          <p>
            <strong>Volatility:</strong> Higher volatility means
            greater price fluctuations.
          </p>

          <p>
            <strong>Maximum Drawdown:</strong> Shows the largest
            historical decline from a previous peak.
          </p>

          <p>
            <strong>Value at Risk:</strong> Estimates a potential
            daily loss under normal market conditions at the
            selected confidence level.
          </p>

          <p>
            <strong>Conditional VaR:</strong> Estimates the average
            loss when losses exceed the VaR threshold.
          </p>

          <p>
            <strong>Sharpe Ratio:</strong> Helps evaluate how much
            return was generated relative to the risk taken.
          </p>
        </div>
      </section>
    );
  };
  // Generate Markdown Research Report
const downloadMarkdownReport = () => {
  if (!researchData) {
    alert("Please analyze a stock before downloading the report.");
    return;
  }

  const report = researchData;

  const markdown = `
# StockMind AI - Stock Research Report

**Stock Symbol:** ${symbol}

**Generated At:** ${new Date().toLocaleString()}

**Research Score:** ${report.research_score ?? "N/A"}/10

**Overall Assessment:** ${report.overall_assessment ?? "N/A"}

---

## Executive Summary

${report.executive_summary || "No summary available."}

## Fundamental Analysis

${JSON.stringify(report.fundamental_analysis || {}, null, 2)}

## Technical Analysis

${JSON.stringify(report.technical_analysis || {}, null, 2)}

## News Analysis

${JSON.stringify(report.news_analysis || {}, null, 2)}

## Risk Analysis

${JSON.stringify(report.risk_analysis || {}, null, 2)}

## Research Strengths

${JSON.stringify(report.strengths || [], null, 2)}

## Research Concerns

${JSON.stringify(report.concerns || [], null, 2)}

## Research Warnings

${JSON.stringify(report.research_warnings || [], null, 2)}

## Missing Data

${JSON.stringify(report.missing_data || {}, null, 2)}

## Cross-Agent Conflicts

${JSON.stringify(report.cross_agent_conflicts || [], null, 2)}

## Disclaimer

${report.disclaimer || "For educational and research purposes only."}
`;

  const blob = new Blob([markdown], {
    type: "text/markdown;charset=utf-8",
  });

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = `${symbol}_StockMind_Report.md`;

  link.click();

  URL.revokeObjectURL(url);
};


// Generate PDF Research Report
const downloadPDFReport = () => {
  if (!researchData) {
    alert("Please analyze a stock before downloading the report.");
    return;
  }

  const report = researchData;
  const pdf = new jsPDF();

  const content = `
STOCKMIND AI
MULTI-AGENT STOCK RESEARCH REPORT

Stock Symbol: ${symbol}
Generated At: ${new Date().toLocaleString()}

Research Score: ${report.research_score ?? "N/A"}/10
Overall Assessment: ${report.overall_assessment ?? "N/A"}

EXECUTIVE SUMMARY

${report.executive_summary || "No summary available."}

FUNDAMENTAL ANALYSIS

${JSON.stringify(report.fundamental_analysis || {}, null, 2)}

TECHNICAL ANALYSIS

${JSON.stringify(report.technical_analysis || {}, null, 2)}

NEWS ANALYSIS

${JSON.stringify(report.news_analysis || {}, null, 2)}

RISK ANALYSIS

${JSON.stringify(report.risk_analysis || {}, null, 2)}

RESEARCH STRENGTHS

${JSON.stringify(report.strengths || [], null, 2)}

RESEARCH CONCERNS

${JSON.stringify(report.concerns || [], null, 2)}

RESEARCH WARNINGS

${JSON.stringify(report.research_warnings || [], null, 2)}

MISSING DATA

${JSON.stringify(report.missing_data || {}, null, 2)}

CROSS-AGENT CONFLICTS

${JSON.stringify(report.cross_agent_conflicts || [], null, 2)}

DISCLAIMER

${report.disclaimer || "For educational and research purposes only."}
`;

  const lines = pdf.splitTextToSize(content, 180);

  let y = 15;

  pdf.setFont("helvetica", "normal");
  pdf.setFontSize(10);

  lines.forEach((line) => {
    if (y > 280) {
      pdf.addPage();
      y = 15;
    }

    pdf.text(line, 15, y);
    y += 6;
  });

  pdf.save(`${symbol}_StockMind_Report.pdf`);
};
  // Complete AI Research Report
  const renderResearchReport = () => {
  if (!researchData) {
    return (
      <div className="result-card">
        <h3>AI Research Report</h3>
        <p>Please analyze a stock first to generate the report.</p>
      </div>
    );
  }

  const score = researchData.research_score ?? 0;

  const fundamental = researchData.fundamental_findings || {};
  const technical = researchData.technical_findings || {};
  const news = researchData.news_analysis || {};
  const risk = researchData.risk_analysis || {};

  // Agent execution details
  const agents = [
    {
      name: "Fundamental Agent",
      status: researchData.agent_status?.fundamental,
      result: fundamental.financial_health || "N/A",
      detail: `Financial Health Score: ${fundamental.score ?? "N/A"}/${fundamental.maximum_score ?? "N/A"}`,
    },
    {
      name: "Technical Agent",
      status: researchData.agent_status?.technical,
      result: technical.signal || "N/A",
      detail: `Trend: ${technical.trend || "N/A"}`,
    },
    {
      name: "News Agent",
      status: researchData.agent_status?.news,
      result: news.overall_sentiment || "N/A",
      detail: `Relevant Articles: ${news.total_articles ?? 0}`,
    },
    {
      name: "Risk Agent",
      status: researchData.agent_status?.risk,
      result: risk.risk_level || "N/A",
      detail: `Annualized Volatility: ${formatNumber(risk.annualized_volatility)}%`,
    },
  ];

  // Overall assessment badge
  const assessment = String(
    researchData.overall_assessment || ""
  ).toLowerCase();

  const verdictClass =
    assessment.includes("positive") || assessment.includes("buy")
      ? "verdict-positive"
      : assessment.includes("negative") || assessment.includes("sell")
      ? "verdict-negative"
      : "verdict-neutral";

  return (
    <section className="research-dashboard">

      <h1>AI Research Report</h1>

      <p>
        Consolidated stock research generated by four specialized
        agents coordinated through the LangGraph Supervisor.
      </p>

      {/* Company Overview */}
      <div className="result-header">
        <div>
          <h2>{researchData.company_name || researchData.symbol}</h2>
          <p>{researchData.symbol}</p>
        </div>

        <div className="assessment">
          <span>Overall Assessment</span>
          <h2>
            <span className={`research-verdict ${verdictClass}`}>
              {researchData.overall_assessment || "N/A"}
            </span>
          </h2>
        </div>
      </div>

      {/* Research Overview Cards */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>{formatNumber(score, 0)}/10</h3>
          <p>Research Score</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData.completed_agents ?? 0}/
            {researchData.total_agents ?? 4}
          </h3>
          <p>Agents Completed</p>
        </div>

        <div className="overview-card">
          <h3>{researchData.symbol}</h3>
          <p>Analyzed Stock</p>
        </div>

        <div className="overview-card">
          <h3>{researchData.overall_assessment || "N/A"}</h3>
          <p>Research Verdict</p>
        </div>

      </div>

      {/* Research Score */}
      <div className="result-card">
        <h2>Research Score</h2>

        <h1>{formatNumber(score, 0)} / 10</h1>

        <div className="score-track">
          <div
            className="score-fill"
            style={{
              width: `${Math.max(0, Math.min(100, score * 10))}%`,
            }}
          ></div>
        </div>

        <p>
          Combined assessment based on fundamental, technical,
          news and historical risk analysis.
        </p>
      </div>
            {/* Research Score Breakdown */}
      <div className="result-card">
        <h2>Research Score Breakdown</h2>

        <p>
          Weighted contributions from all four specialized research agents.
        </p>

        <div className="overview-cards">
          {[
            {
              key: "fundamental",
              label: "Fundamental Analysis",
            },
            {
              key: "technical",
              label: "Technical Analysis",
            },
            {
              key: "news",
              label: "News Analysis",
            },
            {
              key: "risk",
              label: "Risk Analysis",
            },
          ].map(({ key, label }) => {
            const contribution =
              researchData.research_score_breakdown?.[key];

            return (
              <div className="overview-card" key={key}>
                <h3>
                  {contribution
                    ? `${contribution.earned}/${contribution.maximum}`
                    : "N/A"}
                </h3>

                <p>{label}</p>
              </div>
            );
          })}
        </div>

        <p>
          <strong>Research Data Coverage:</strong>{" "}
          {researchData.research_score_coverage != null
            ? `${formatNumber(
                researchData.research_score_coverage,
                1
              )}%`
            : "N/A"}
        </p>
      </div>
      {/* Executive Summary */}
<div className="result-card">
  <h2>Executive Summary</h2>

  <p>
    {researchData.executive_summary || "No summary available."}
  </p>

  <div style={{
    display: "flex",
    gap: "12px",
    flexWrap: "wrap",
    marginTop: "20px"
  }}>
    <button
      type="button"
      onClick={downloadPDFReport}
      style={{
        padding: "12px 20px",
        background: "#2563eb",
        color: "#fff",
        border: "none",
        borderRadius: "8px",
        cursor: "pointer",
        fontWeight: "bold"
      }}
    >
      Download PDF Report
    </button>

    <button
      type="button"
      onClick={downloadMarkdownReport}
      style={{
        padding: "12px 20px",
        background: "#059669",
        color: "#fff",
        border: "none",
        borderRadius: "8px",
        cursor: "pointer",
        fontWeight: "bold"
      }}
    >
      Download Markdown Report
    </button>
  </div>
</div>

      {/* Agent Execution Status */}
      <div className="result-card">
        <h2>AI Agent Execution Status</h2>

        <div className="agent-results-grid">
          {agents.map((agent) => (
            <div className="result-card" key={agent.name}>
              <h3>{agent.name}</h3>

              <p>
                Status: <strong>{agent.status || "Unknown"}</strong>
              </p>

              <h2>{agent.result}</h2>

              <p>{agent.detail}</p>
            </div>
          ))}
        </div>
      </div>
            {/* Data Quality and Conflict Detection */}
      <div className="result-card">
        <h2>Data Quality & Conflict Detection</h2>

        <h3>Missing Data Details</h3>

        {Object.entries(researchData.missing_data || {}).map(
          ([agent, fields]) => (
            <p key={agent}>
              <strong>{agent}:</strong>{" "}
              {fields.length > 0
                ? fields.join(", ")
                : "No missing required fields"}
            </p>
          )
        )}

        <hr />

        <h3>Cross-Agent Conflicts</h3>

        <p>
          Conflict Status:{" "}
          <strong>
            {researchData.conflict_detected
              ? "Conflicts Detected"
              : "No Conflicts Detected"}
          </strong>
        </p>

        {researchData.cross_agent_conflicts?.length > 0 ? (
          <ul>
            {researchData.cross_agent_conflicts.map(
              (conflict, index) => (
                <li key={index}>{conflict}</li>
              )
            )}
          </ul>
        ) : (
          <p>No cross-agent conflicts detected.</p>
        )}
      </div>
      {/* Detailed Agent Findings */}
      <div className="result-card">
        <h2>Detailed Agent Findings</h2>

        <h3>Fundamental Analysis</h3>

        <p>
          Financial Health: {fundamental.financial_health || "N/A"}
        </p>

        <p>
          Financial Score: {fundamental.score ?? "N/A"}/
          {fundamental.maximum_score ?? "N/A"}
        </p>

        <p>
          Current Price: ₹{formatNumber(fundamental.current_price)}
        </p>

        <hr />

        <h3>Technical Analysis</h3>

        <p>Trading Signal: {technical.signal || "N/A"}</p>

        <p>Market Trend: {technical.trend || "N/A"}</p>

        <p>RSI: {formatNumber(technical.rsi)}</p>

        <p>
          {technical.explanation ||
            "No technical explanation available."}
        </p>

        <hr />

        <h3>News Analysis</h3>

        <p>Sentiment: {news.overall_sentiment || "N/A"}</p>

        <p>Relevant Articles: {news.total_articles ?? 0}</p>

        <p>
          Unrelated Articles Filtered:{" "}
          {news.rejected_unrelated_articles ?? 0}
        </p>

        <p>
          Conflicting Reports:{" "}
          {news.conflicting_reports ? "Yes" : "No"}
        </p>

        <hr />

        <h3>Risk Analysis</h3>

        <p>Risk Level: {risk.risk_level || "N/A"}</p>

        <p>
          Annualized Volatility:{" "}
          {formatNumber(risk.annualized_volatility)}%
        </p>

        <p>
          Maximum Drawdown:{" "}
          {formatNumber(risk.maximum_drawdown)}%
        </p>

        <p>
          Value at Risk (95%):{" "}
          {formatNumber(risk.value_at_risk_95)}%
        </p>

        <p>
          Conditional VaR (95%):{" "}
          {formatNumber(risk.conditional_value_at_risk_95)}%
        </p>

        <p>
          Sharpe Ratio: {formatNumber(risk.sharpe_ratio)}
        </p>
      </div>

      {/* Research Strengths */}
      {renderList(
        "Research Strengths",
        researchData.strengths,
        "No strengths available."
      )}

      {/* Research Concerns */}
      {renderList(
        "Research Concerns",
        researchData.concerns,
        "No concerns available."
      )}

      {/* Research Warnings */}
      {renderList(
        "Research Warnings",
        researchData.research_warnings,
        "No research warnings."
      )}

      {/* Research Methodology */}
      <div className="result-card">
        <h2>Research Methodology</h2>

        <p>
          The LangGraph Supervisor coordinates four specialized
          agents. Their findings are combined into a consolidated
          research report.
        </p>

        <p>
          Fundamental Analysis evaluates financial health.
          Technical Analysis evaluates price trends and indicators.
          News Analysis evaluates relevant company news.
          Risk Analysis measures historical volatility and downside risk.
        </p>
      </div>

      {/* Disclaimer */}
      <div className="result-card">
        <h3>Disclaimer</h3>

        <p>
          {researchData.disclaimer ||
            "This report is for educational and research purposes only."}
        </p>
      </div>

        </section>
  );
};
const renderResearchHistory = () => {
  const getAssessment = (score) =>
    score >= 7 ? "Positive" : score >= 4 ? "Neutral" : "Negative";

  const getScoreColor = (score) =>
    score >= 7 ? "#4ade80" : score >= 4 ? "#facc15" : "#f87171";
  const filteredHistory = historyData.filter((item) =>
  item.symbol?.toLowerCase().includes(historySearch.toLowerCase())
);

  return (
    <div className="result-card">
      <h2>Research History</h2>

      <p style={{ color: "#94a3b8" }}>
        View your previously analyzed stocks and research results.
      </p>

      <div className="overview-cards">
        <div className="overview-card">
          <h3>{historyData.length}</h3>
          <p>Total Research Analyses</p>
        </div>

        <div className="overview-card">
          <h3>
            {historyData.length > 0
              ? (
                  historyData.reduce(
                    (total, item) => total + (item.research_score || 0),
                    0
                  ) / historyData.length
                ).toFixed(1) + "/10"
              : "N/A"}
          </h3>
          <p>Average Research Score</p>
        </div>
      </div>

      {historyLoading && <p>Loading research history...</p>}

      {historyError && (
        <p style={{ color: "#f87171" }}>{historyError}</p>
      )}

      {!historyLoading && !historyError && historyData.length === 0 && (
        <p>No previous research records found.</p>
      )}
      {!historyLoading && historyData.length > 0 && (
  <>
    <div style={{ marginTop: "25px", marginBottom: "15px" }}>
      <input
        type="text"
        placeholder="Search by stock symbol (e.g. TCS.NS)"
        value={historySearch}
        onChange={(e) => setHistorySearch(e.target.value)}
        style={{
          padding: "12px 15px",
          width: "100%",
          maxWidth: "350px",
          borderRadius: "8px",
          border: "1px solid #475569",
          background: "#1e293b",
          color: "white",
          outline: "none",
        }}
      />
    </div>
        {filteredHistory.length === 0 && (
  <p style={{ color: "#facc15", marginTop: "15px" }}>
    No matching stocks found.
  </p>
)}
        <div style={{ overflowX: "auto", marginTop: "25px" }}>
        {filteredHistory.length === 0 && (
  <p style={{ color: "#facc15", marginTop: "15px" }}>
    No matching stocks found.
  </p>
)}
          <table
            style={{
              width: "100%",
              borderCollapse: "collapse",
              textAlign: "left",
              minWidth: "650px",
            }}
          >
            <thead>
              <tr style={{ background: "#1e293b", color: "#a5b4fc" }}>
                <th style={{ padding: "16px" }}>Stock Symbol</th>
                <th style={{ padding: "16px" }}>Assessment</th>
                <th style={{ padding: "16px" }}>Research Score</th>
                <th style={{ padding: "16px" }}>Analysis Date</th>
              </tr>
            </thead>

            <tbody>
              {filteredHistory.map((item, index) => (
                <tr
                  key={item.id || index}
                  style={{ borderBottom: "1px solid #293449" }}
                >
                  <td style={{ padding: "16px", fontWeight: "700" }}>
                    {item.symbol}
                  </td>

                  <td style={{ padding: "16px" }}>
                    <span
                      style={{
                        color: getScoreColor(item.research_score),
                        fontWeight: "700",
                      }}
                    >
                      {getAssessment(item.research_score)}
                    </span>
                  </td>

                  <td style={{ padding: "16px" }}>
                    <strong>{item.research_score}/10</strong>
                  </td>

                  <td style={{ padding: "16px", color: "#cbd5e1" }}>
                    {item.created_at
                      ? new Date(item.created_at).toLocaleString()
                      : "N/A"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
                </div>
  </>
)}
    </div>
  );
};
  const authInputStyle = {
  width: "100%",
  padding: "12px",
  marginBottom: "15px",
  background: "#1f2937",
  color: "#fff",
  border: "1px solid #374151",
  borderRadius: "6px",
  boxSizing: "border-box",
  outline: "none",
};
  const renderCurrentPage = () => {
  switch (activePage) {
    case "dashboard":
      return renderDashboard();

    case "Fundamental Analysis":
      return renderFundamentalAnalysis();

    case "Technical Analysis":
      return renderTechnicalAnalysis();

    case "News Analysis":
      return renderNewsAnalysis();

    case "Risk Analysis":
      return renderRiskAnalysis();

    case "AI Research Report":
      return renderResearchReport();
    case "Research History":
      return renderResearchHistory();
    case "My Watchlist":
      return renderSavedStocks();
    default:
      return renderDashboard();
    }
};

// Authentication loading screen
if (authChecking) {
  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      justifyContent: "center",
      alignItems: "center",
      background: "#0b1020",
      color: "#fff"
    }}>
      Checking authentication...
    </div>
  );
}

// Login and registration screen
if (!token) {
  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      justifyContent: "center",
      alignItems: "center",
      background: "#0b1020",
      color: "#fff"
    }}>
      <form onSubmit={handleAuth} style={{
        width: "350px",
        padding: "30px",
        background: "#111827",
        borderRadius: "12px",
        border: "1px solid #293449"
      }}>
        <h2 style={{ textAlign: "center" }}>StockMind AI</h2>
        <p style={{ textAlign: "center", color: "#94a3b8" }}>
          {authMode === "login" ? "Welcome Back" : "Create Your Account"}
        </p>

        {authMode === "register" && (
          <input
            type="text"
            placeholder="Full Name"
            value={authName}
            onChange={(e) => setAuthName(e.target.value)}
            required
            style={authInputStyle}
          />
        )}

        <input
          type="email"
          placeholder="Email"
          value={authEmail}
          onChange={(e) => setAuthEmail(e.target.value)}
          required
          style={authInputStyle}
        />

        <input
          type="password"
          placeholder="Password"
          value={authPassword}
          onChange={(e) => setAuthPassword(e.target.value)}
          required
          style={authInputStyle}
        />

        {authError && (
          <p style={{ color: "#f87171" }}>{authError}</p>
        )}

        <button type="submit" disabled={authLoading} style={{
          width: "100%",
          padding: "12px",
          background: "#2563eb",
          color: "#fff",
          border: "none",
          borderRadius: "6px",
          cursor: "pointer"
        }}>
          {authLoading
            ? "Please wait..."
            : authMode === "login"
            ? "Login"
            : "Register"}
        </button>

        <p style={{ textAlign: "center", marginTop: "20px" }}>
          {authMode === "login"
            ? "Don't have an account?"
            : "Already have an account?"}
          <button
            type="button"
            onClick={() => {
              setAuthMode(authMode === "login" ? "register" : "login");
              setAuthError("");
            }}
            style={{
              background: "none",
              border: "none",
              color: "#60a5fa",
              cursor: "pointer",
              marginLeft: "5px"
            }}
          >
            {authMode === "login" ? "Register" : "Login"}
          </button>
        </p>
      </form>
    </div>
  );
}

return (
  <div
    style={{
      display: "flex",
      minHeight: "100vh",
      background: "#0b1020",
      color: "#e5e7eb",
      fontFamily: "Arial, sans-serif",
    }}
  >
    {/* Sidebar navigation */}
    <aside
      style={{
        width: "250px",
        minWidth: "250px",
        padding: "25px 15px",
        background: "#111827",
        borderRight: "1px solid #293449",
        boxSizing: "border-box",
      }}
    >
      <div style={{ textAlign: "center", marginBottom: "35px" }}>
        <h2 style={{ margin: "0 0 6px" }}>StockMind AI</h2>
        <p style={{ margin: 0, color: "#94a3b8", fontSize: "12px" }}>
          Multi-Agent Stock Analyst
        </p>
      </div>

      <nav style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
        {menuItems.map((item) => {
          const Icon = item.icon;
          const pageKey =
            item.name === "Dashboard" ? "dashboard" : item.name;
          const selected = activePage === pageKey;

          return (
            <button
              key={item.name}
              type="button" aria-current={selected ? "page" : undefined}
              onClick={() => {
   setActivePage(pageKey);

if (pageKey === "Research History") {
  fetchResearchHistory();
}

if (pageKey === "My Watchlist") {
  fetchSavedStocks();
}
}}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "12px",
                width: "100%",
                padding: "13px",
                border: selected ? "1px solid #6366f1" : "1px solid transparent",
                borderRadius: "9px",
                cursor: "pointer",
                textAlign: "left",
                color: selected ? "#ffffff" : "#cbd5e1",
                background: selected ? "#3730a3" : "transparent",
                fontSize: "14px",
                fontWeight: selected ? "700" : "500",
              }}
            >
              <Icon size={19} />
              {item.name}
            </button>
          );
        })}
      </nav>
    </aside>

    {/* Main application content */}
    <main
      style={{
        flex: 1,
        minWidth: 0,
        padding: "28px",
        overflowX: "hidden",
        boxSizing: "border-box",
      }}
    >
      {/* Stock search and research controls */}
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "18px",
          marginBottom: "28px",
          padding: "18px 20px",
          background: "#111827",
          border: "1px solid #293449",
          borderRadius: "14px",
        }}
      >
        <div>
          <p
            style={{
              margin: "0 0 5px",
              color: "#a5b4fc",
              fontSize: "11px",
              fontWeight: 700,
              letterSpacing: "1.2px",
            }}
          >
            STOCKMIND AI
          </p>
          <h2 style={{ margin: 0, fontSize: "20px" }}>
            Multi-Agent Stock Research
          </h2>
          <p style={{ margin: "6px 0 0", color: "#94a3b8", fontSize: "13px" }}>
            Enter a stock symbol to run all four research agents.
          </p>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            handleResearch();
          }}
          style={{
            display: "flex",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <input
            type="text"
            value={symbol}
            onChange={(event) => setSymbol(event.target.value)}
            placeholder="Enter stock symbol (e.g. TCS.NS)"
            aria-label="Stock symbol"
            disabled={loading}
            style={{
              width: "min(280px, 60vw)",
              minWidth: "190px",
              padding: "12px 14px",
              border: "1px solid #475569",
              borderRadius: "8px",
              outline: "none",
              color: "#f8fafc",
              background: "#0b1020",
              fontSize: "14px",
              boxSizing: "border-box",
            }}
          />
          <button
            type="submit"
            disabled={loading}
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: "8px",
              padding: "12px 18px",
              border: "none",
              borderRadius: "8px",
              color: "#ffffff",
              background: loading ? "#475569" : "#4f46e5",
              cursor: loading ? "not-allowed" : "pointer",
              fontSize: "14px",
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            <Search size={17} />
            {loading ? "Analyzing..." : "Analyze Stock"}
          </button>
          <button
  type="button"
  onClick={async () => {
    if (!symbol.trim()) {
      alert("Please enter a stock symbol.");
      return;
    }

    try {
      await axios.post(
        `${API_URL}/saved-stocks`,
        null,
        {
          params: { symbol: symbol.trim() },
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      alert(`${symbol.toUpperCase()} saved successfully!`);
      await fetchSavedStocks();
    } catch (error) {
      alert(
        error.response?.data?.detail ||
        "Unable to save stock."
      );
    }
  }}
  style={{
    padding: "12px 18px",
    border: "1px solid #6366f1",
    borderRadius: "8px",
    color: "#ffffff",
    background: "#312e81",
    cursor: "pointer",
    fontWeight: 700,
  }}
>
  + Save Stock
</button>
                </form>

        <button
          onClick={handleLogout}
          style={{
            padding: "11px 18px",
            background: "#dc2626",
            color: "#ffffff",
            border: "none",
            borderRadius: "8px",
            cursor: "pointer",
            fontWeight: 700,
          }}
        >
          Logout
        </button>
      </header>

      {error && (
        <div
          role="alert"
          style={{
            marginBottom: "20px",
            padding: "13px 16px",
            border: "1px solid rgba(248, 113, 113, 0.5)",
            borderRadius: "9px",
            color: "#fecaca",
            background: "rgba(127, 29, 29, 0.25)",
          }}
        >
          {error}
        </div>
      )}

      {loading && (
        <div
          role="status"
          style={{
            marginBottom: "20px",
            padding: "13px 16px",
            border: "1px solid rgba(129, 140, 248, 0.4)",
            borderRadius: "9px",
            color: "#c7d2fe",
            background: "rgba(49, 46, 129, 0.2)",
          }}
        >
          Running stock research. The four agents are gathering and analyzing data...
        </div>

      )}
            {renderCurrentPage()}
    </main>
  </div>
);
}

export default App;