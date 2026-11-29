
import React, { useState } from "react";
import "./Module2Data.css";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Area,
  AreaChart,
} from "recharts";

function StockPriceChart({ data }) {
  if (!data || data.length === 0) {
    return <p>No historical price data available.</p>;
  }

  const chartData = data.map((item) => ({
    ...item,
    date: item.date,
    close: Number(item.close),
    open: Number(item.open),
    high: Number(item.high),
    low: Number(item.low),
    volume: Number(item.volume),
  }));

  return (
    <div className="m2-chart-container">
      <h3>Historical Closing Price</h3>

      <ResponsiveContainer width="100%" height={350}>
        <AreaChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" />

          <XAxis
            dataKey="date"
            tick={{ fontSize: 12 }}
            minTickGap={30}
          />

          <YAxis
            domain={["auto", "auto"]}
            tickFormatter={(value) => `$${value}`}
          />

          <Tooltip
            formatter={(value) => [`$${Number(value).toFixed(2)}`, "Close"]}
            labelFormatter={(label) => `Date: ${label}`}
          />

          <Legend />

          <Area
            type="monotone"
            dataKey="close"
            stroke="#2563eb"
            fill="#93c5fd"
            fillOpacity={0.35}
            strokeWidth={2}
            name="Closing Price"
          />
        </AreaChart>
      </ResponsiveContainer>

      <h3>Stock Price Trend</h3>

      <ResponsiveContainer width="100%" height={350}>
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" />

          <XAxis
            dataKey="date"
            tick={{ fontSize: 12 }}
            minTickGap={30}
          />

          <YAxis
            domain={["auto", "auto"]}
            tickFormatter={(value) => `$${value}`}
          />

          <Tooltip
            formatter={(value) => `$${Number(value).toFixed(2)}`}
          />

          <Legend />

          <Line
            type="monotone"
            dataKey="close"
            stroke="#16a34a"
            strokeWidth={2}
            dot={false}
            name="Closing Price"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}


const API_URL = "http://127.0.0.1:8000";

const PERIODS = [
  "1 Month",
  "3 Months",
  "6 Months",
  "1 Year",
  "5 Years",
];

const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];

function Module2Data({ token }) {
  const [query, setQuery] = useState("");
  const [stocks, setStocks] = useState([]);
  const [selectedStock, setSelectedStock] = useState(null);

  const [market, setMarket] = useState("NASDAQ");
  const [period, setPeriod] = useState("3 Months");

  const [marketData, setMarketData] = useState(null);
  const [profile, setProfile] = useState(null);
  const [financials, setFinancials] = useState(null);
  const [sourceData, setSourceData] = useState(null);
  const [validation, setValidation] = useState(null);
  const [marketValidation, setMarketValidation] = useState(null);

  const [activeTab, setActiveTab] = useState("prices");

  const [loading, setLoading] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [error, setError] = useState("");

  const headers = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };

  async function searchStocks() {
    if (!query.trim()) {
      setError("Enter a company name or ticker symbol.");
      return;
    }

    setError("");
    setSearchLoading(true);
    setStocks([]);
    setSelectedStock(null);

    try {
      const response = await fetch(
        `${API_URL}/stocks/search?q=${encodeURIComponent(query)}`,
        {
          headers,
        }
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(
          result.detail || "Stock search failed."
        );
      }

      setStocks(Array.isArray(result) ? result : []);

      if (!Array.isArray(result) || result.length === 0) {
        setError("No matching stocks were found.");
      }
    } catch (err) {
      setError(err.message || "Unable to search stocks.");
    } finally {
      setSearchLoading(false);
    }
  }

  function selectStock(stock) {
    setSelectedStock(stock);

    setMarketData(null);
    setProfile(null);
    setFinancials(null);
    setSourceData(null);
    setValidation(null);
    setMarketValidation(null);

    setError("");
  }

  async function fetchEndpoint(endpoint) {
    const response = await fetch(`${API_URL}${endpoint}`, {
      headers,
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(
        result.detail || "Request failed."
      );
    }

    return result;
  }

  async function loadHistoricalData() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setMarketData(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/market-data?analysis_period=${encodeURIComponent(
          period
        )}`
      );

      setMarketData(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadProfile() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setProfile(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/profile`
      );

      setProfile(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadFinancials() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setFinancials(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/financial-statements`
      );

      setFinancials(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadSourceData() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setSourceData(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/data-source?analysis_period=${encodeURIComponent(
          period
        )}`
      );

      setSourceData(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadValidation() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setValidation(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/validate-data`
      );

      setValidation(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadMarketValidation() {
    if (!selectedStock) {
      setError("Select a stock first.");
      return;
    }

    setLoading(true);
    setError("");
    setMarketValidation(null);

    try {
      const result = await fetchEndpoint(
        `/stocks/${encodeURIComponent(
          selectedStock.symbol
        )}/market-validation?market=${encodeURIComponent(
          market
        )}`
      );

      setMarketValidation(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function renderObject(value) {
    if (
      value === null ||
      value === undefined
    ) {
      return "N/A";
    }

    if (typeof value === "object") {
      return JSON.stringify(value, null, 2);
    }

    return String(value);
  }

  function renderFinancialStatement(statement) {
    if (!statement || Object.keys(statement).length === 0) {
      return <p>No data available.</p>;
    }

    return (
      <div className="m2-json">
        <pre>
          {JSON.stringify(statement, null, 2)}
        </pre>
      </div>
    );
  }

  return (
    <div className="module2-container">

      <div className="m2-heading">
        <h1>Stock Market Data</h1>
        <p>
          Search stocks, retrieve historical prices,
          profiles and financial statements.
        </p>
      </div>

      {/* SEARCH */}

      <section className="m2-card">

        <h2>Search Companies</h2>

        <div className="m2-search-row">

          <input
            type="text"
            value={query}
            placeholder="Enter company name or ticker"
            onChange={(e) => setQuery(e.target.value)}
          />

          <button
            onClick={searchStocks}
            disabled={searchLoading}
          >
            {searchLoading ? "Searching..." : "Search"}
          </button>

        </div>

        {stocks.length > 0 && (
          <div className="m2-results">

            {stocks.map((stock, index) => (
              <button
                key={`${stock.symbol}-${index}`}
                className="m2-stock-result"
                onClick={() => selectStock(stock)}
              >

                <div>
                  <strong>{stock.symbol}</strong>
                  <span>{stock.company_name}</span>
                </div>

                <small>
                  Exchange: {stock.listing_exchange}
                </small>

              </button>
            ))}

          </div>
        )}

      </section>

      {/* SELECTED STOCK */}

      {selectedStock && (
        <section className="m2-card">

          <h2>Selected Stock</h2>

          <div className="m2-selected-stock">

            <div>
              <h3>{selectedStock.company_name}</h3>
              <p>
                Ticker: <strong>{selectedStock.symbol}</strong>
              </p>
              <p>
                Listing Exchange:
                {selectedStock.listing_exchange}
              </p>
            </div>

          </div>

          <div className="m2-controls">

            <div>
              <label>Market</label>

              <select
                value={market}
                onChange={(e) => {
                  setMarket(e.target.value);
                  setMarketValidation(null);
                }}
              >
                {MARKETS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label>Analysis Period</label>

              <select
                value={period}
                onChange={(e) => {
                  setPeriod(e.target.value);
                  setMarketData(null);
                  setSourceData(null);
                }}
              >
                {PERIODS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>

          </div>

        </section>
      )}

      {/* TABS */}

      {selectedStock && (
        <section className="m2-card">

          <div className="m2-tabs">

            <button
              className={
                activeTab === "prices"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("prices")}
            >
              Historical Prices
            </button>

            <button
              className={
                activeTab === "profile"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("profile")}
            >
              Company Profile
            </button>

            <button
              className={
                activeTab === "financials"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("financials")}
            >
              Financial Statements
            </button>

            <button
              className={
                activeTab === "source"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("source")}
            >
              Data Source
            </button>

            <button
              className={
                activeTab === "validation"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("validation")}
            >
              Validation
            </button>

            <button
              className={
                activeTab === "market"
                  ? "active"
                  : ""
              }
              onClick={() => setActiveTab("market")}
            >
              Market
            </button>

          </div>

          {error && (
            <div className="m2-error">
              {error}
            </div>
          )}

          {loading && (
            <div className="m2-loading">
              Loading data...
            </div>
          )}

          {/* HISTORICAL PRICES */}
          {activeTab === "prices" && (
            <div>
              <button
                className="m2-action"
                onClick={loadHistoricalData}
                disabled={loading}
              >
                Retrieve Historical Prices
              </button>

              {marketData && (
                <div className="m2-data-content">
                  <StockPriceChart data={marketData.historical_data || []} />

                  <h3>Historical Summary</h3>
                  <div className="m2-stats-grid">
                    <div className="m2-stat"><span>Starting Price</span><strong>{marketData.starting_price}</strong></div>
                    <div className="m2-stat"><span>Ending Price</span><strong>{marketData.ending_price}</strong></div>
                    <div className="m2-stat"><span>Highest Price</span><strong>{marketData.highest_price}</strong></div>
                    <div className="m2-stat"><span>Lowest Price</span><strong>{marketData.lowest_price}</strong></div>
                    <div className="m2-stat"><span>Average Price</span><strong>{marketData.average_price}</strong></div>
                    <div className="m2-stat"><span>Price Change</span><strong>{marketData.price_change}</strong></div>
                    <div className="m2-stat"><span>Percentage Change</span><strong>{marketData.percentage_change}%</strong></div>
                    <div className="m2-stat"><span>Records</span><strong>{marketData.records_count}</strong></div>
                  </div>

                  <h3>Historical OHLCV</h3>
                  <p>Period: {marketData.analysis_period}</p>
                  <p>From: {marketData.data_start_date} To: {marketData.data_end_date}</p>

                  <div className="m2-table-wrapper">
                    <table className="m2-table">
                      <thead><tr><th>Date</th><th>Open</th><th>High</th><th>Low</th><th>Close</th><th>Volume</th></tr></thead>
                      <tbody>
                        {(marketData.historical_data || []).map((record, index) => (
                          <tr key={`${record.date}-${index}`}>
                            <td>{record.date}</td><td>{record.open}</td><td>{record.high}</td><td>{record.low}</td><td>{record.close}</td>
                            <td>{Number(record.volume).toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* PROFILE */}

          {activeTab === "profile" && (
            <div>

              <button
                className="m2-action"
                onClick={loadProfile}
                disabled={loading}
              >
                Retrieve Company Profile
              </button>

              {profile && (
                <div className="m2-data-content">

                  <h3>Company Profile</h3>

                  <div className="m2-profile-grid">

                    {Object.entries(profile).map(
                      ([key, value]) => (
                        <div
                          className="m2-profile-item"
                          key={key}
                        >
                          <strong>{key.replace(/_/g, " ")}</strong>
                          <span>
                            {renderObject(value)}
                          </span>
                        </div>
                      )
                    )}

                  </div>

                </div>
              )}

            </div>
          )}

          {/* FINANCIAL STATEMENTS */}

          {activeTab === "financials" && (
            <div>

              <button
                className="m2-action"
                onClick={loadFinancials}
                disabled={loading}
              >
                Retrieve Financial Statements
              </button>

              {financials && (
                <div className="m2-data-content">

                  <h3>Income Statement</h3>

                  {renderFinancialStatement(
                    financials.income_statement
                  )}

                  <h3>Balance Sheet</h3>

                  {renderFinancialStatement(
                    financials.balance_sheet
                  )}

                  <h3>Cash Flow Statement</h3>

                  {renderFinancialStatement(
                    financials.cash_flow
                  )}

                  <p>
                    Source: {financials.data_source}
                  </p>

                  <p>
                    Retrieved At: {financials.retrieved_at}
                  </p>

                </div>
              )}

            </div>
          )}

          {/* SOURCE */}

          {activeTab === "source" && (
            <div>

              <button
                className="m2-action"
                onClick={loadSourceData}
                disabled={loading}
              >
                Retrieve Data Source
              </button>

              {sourceData && (
                <div className="m2-data-content">

                  <h3>Retrieval Information</h3>

                  <div className="m2-profile-grid">

                    {Object.entries(sourceData).map(
                      ([key, value]) => (
                        <div
                          className="m2-profile-item"
                          key={key}
                        >
                          <strong>
                            {key.replace(/_/g, " ")}
                          </strong>

                          <span>
                            {renderObject(value)}
                          </span>
                        </div>
                      )
                    )}

                  </div>

                </div>
              )}

            </div>
          )}

          {/* VALIDATION */}

          {activeTab === "validation" && (
            <div>

              <button
                className="m2-action"
                onClick={loadValidation}
                disabled={loading}
              >
                Validate Historical Data
              </button>

              {validation && (
                <div className="m2-data-content">

                  <h3>Data Validation Report</h3>

                  <div
                    className={
                      validation.validation_passed
                        ? "m2-validation-pass"
                        : "m2-validation-fail"
                    }
                  >
                    {validation.validation_passed
                      ? "Validation Passed"
                      : "Validation Issues Found"}
                  </div>

                  <div className="m2-profile-grid">

                    {Object.entries(validation).map(
                      ([key, value]) => (
                        <div
                          className="m2-profile-item"
                          key={key}
                        >
                          <strong>
                            {key.replace(/_/g, " ")}
                          </strong>

                          <span>
                            {renderObject(value)}
                          </span>
                        </div>
                      )
                    )}

                  </div>

                </div>
              )}

            </div>
          )}

          {/* MARKET VALIDATION */}

          {activeTab === "market" && (
            <div>

              <button
                className="m2-action"
                onClick={loadMarketValidation}
                disabled={loading}
              >
                Validate Selected Market
              </button>

              {marketValidation && (
                <div className="m2-data-content">

                  <h3>Market Validation Result</h3>

                  <div className="m2-profile-grid">

                    {Object.entries(
                      marketValidation
                    ).map(([key, value]) => (
                      <div
                        className="m2-profile-item"
                        key={key}
                      >
                        <strong>
                          {key.replace(/_/g, " ")}
                        </strong>

                        <span>
                          {renderObject(value)}
                        </span>
                      </div>
                    ))}

                  </div>

                </div>
              )}

            </div>
          )}

        </section>
      )}

      {!selectedStock && (
        <div className="m2-empty">
          Search and select a stock to retrieve
          historical market data.
        </div>
      )}

    </div>
  );
}

export default Module2Data;