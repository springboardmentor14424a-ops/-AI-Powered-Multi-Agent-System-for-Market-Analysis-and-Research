import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from "recharts";
import "./Watchlist.css";

const LINE_COLORS = [
  "#2563eb", "#dc2626", "#16a34a", "#9333ea",
  "#ea580c", "#0891b2", "#be185d", "#65a30d"
];

function Watchlist({ token }) {
  const [ticker, setTicker] = useState("");
  const [stocks, setStocks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // NEW: forecast states
  const [selected, setSelected] = useState([]);
  const [forecastData, setForecastData] = useState(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [forecastError, setForecastError] = useState("");
  const [showPercent, setShowPercent] = useState(false);

  const headers = {
    Authorization: `Bearer ${token}`
  };

  // Fetch saved stocks
  const fetchWatchlist = async () => {
    try {
      const response = await axios.get(
        "http://127.0.0.1:8000/watchlist/",
        { headers }
      );
      setStocks(response.data);
      setError("");
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to load watchlist"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWatchlist();
  }, [token]);

  // Add a stock
  const handleAdd = async (e) => {
    e.preventDefault();

    if (!ticker.trim()) {
      setError("Please enter a stock ticker");
      return;
    }

    try {
      const response = await axios.post(
        "http://127.0.0.1:8000/watchlist/add",
        { ticker: ticker.trim().toUpperCase() },
        { headers }
      );

      setMessage(response.data.message);
      setTicker("");
      setError("");
      fetchWatchlist();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to add stock"
      );
      setMessage("");
    }
  };

  // Remove a stock (now receives the whole stock object)
  const handleRemove = async (stock) => {
    try {
      await axios.delete(
        `http://127.0.0.1:8000/watchlist/${stock.id}`,
        { headers }
      );

      setMessage("Stock removed successfully");
      setError("");
      setSelected((prev) => prev.filter((t) => t !== stock.ticker));
      fetchWatchlist();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to remove stock"
      );
    }
  };

  // ---------- NEW: selection ----------
  const toggleSelect = (t) => {
    setSelected((prev) =>
      prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t]
    );
  };

  const selectAll = () => setSelected(stocks.map((s) => s.ticker));
  const clearSelection = () => setSelected([]);

  // ---------- NEW: call the forecast API ----------
  const fetchForecast = async () => {
    if (selected.length === 0) {
      setForecastError("Select at least one stock first.");
      return;
    }

    try {
      setForecastLoading(true);
      setForecastError("");
      setForecastData(null);

      const response = await axios.get(
        "http://127.0.0.1:8000/watchlist/forecast",
        {
          params: { tickers: selected.join(",") },
          headers
        }
      );

      setForecastData(response.data);
    } catch (err) {
      setForecastError(
        err.response?.data?.detail || "Unable to generate forecast"
      );
    } finally {
      setForecastLoading(false);
    }
  };

  // ---------- NEW: reshape API data into rows Recharts understands ----------
  // One row per date: { date, TCS.NS: 3840, TCS.NS__f: 3852, INFY.NS: ... }
  // "__f" columns are the forecast lines.
  const { chartRows, okTickers, failed } = useMemo(() => {
    if (!forecastData) return { chartRows: [], okTickers: [], failed: [] };

    const ok = Object.keys(forecastData).filter((t) => !forecastData[t].error);
    const bad = Object.keys(forecastData).filter((t) => forecastData[t].error);
    const rows = {};

    ok.forEach((t) => {
      const { history, forecast } = forecastData[t];
      const base = history[0].close;

      // normal price, or % change from the first day shown
      const val = (v) =>
        showPercent ? Number(((v / base - 1) * 100).toFixed(2)) : v;

      history.forEach((p) => {
        rows[p.date] = rows[p.date] || { date: p.date };
        rows[p.date][t] = val(p.close);
      });

      // start the dashed line at the last real point so the two lines join
      const last = history[history.length - 1];
      rows[last.date][`${t}__f`] = val(last.close);

      forecast.forEach((p) => {
        rows[p.date] = rows[p.date] || { date: p.date };
        rows[p.date][`${t}__f`] = val(p.close);
      });
    });

    return {
      chartRows: Object.values(rows).sort((a, b) =>
        a.date.localeCompare(b.date)
      ),
      okTickers: ok,
      failed: bad
    };
  }, [forecastData, showPercent]);

  const formatPrice = (value) =>
    new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 2
    }).format(value);

  return (
    <div className="watchlist-container">
      <h2>My Watchlist</h2>
      <p>Save and manage the stocks you want to track.</p>

      <form onSubmit={handleAdd} className="watchlist-form">
        <input
          type="text"
          placeholder="Enter ticker (e.g. TCS.NS)"
          value={ticker}
          onChange={(e) => setTicker(e.target.value)}
        />
        <button type="submit">Add to Watchlist</button>
      </form>

      {error && <p className="watchlist-error">{error}</p>}
      {message && <p className="watchlist-success">{message}</p>}

      <h3>Saved Stocks</h3>

      {loading ? (
        <p>Loading watchlist...</p>
      ) : stocks.length === 0 ? (
        <p>Your watchlist is empty. Add your first stock!</p>
      ) : (
        <>
          <div className="watchlist-list">
            {stocks.map((stock) => (
              <div className="watchlist-item" key={stock.id}>
                <label className="watchlist-check">
                  <input
                    type="checkbox"
                    checked={selected.includes(stock.ticker)}
                    onChange={() => toggleSelect(stock.ticker)}
                  />
                  <span>{stock.ticker}</span>
                </label>

                <button onClick={() => handleRemove(stock)}>Remove</button>
              </div>
            ))}
          </div>

          {/* NEW: forecast controls */}
          <div className="forecast-actions">
            <button type="button" onClick={selectAll}>Select all</button>
            <button type="button" onClick={clearSelection}>Clear</button>
            <button
              type="button"
              className="forecast-run-btn"
              onClick={fetchForecast}
              disabled={forecastLoading || selected.length === 0}
            >
              {forecastLoading
                ? "Generating forecast..."
                : `Show Forecast (${selected.length})`}
            </button>
          </div>
        </>
      )}

      {forecastError && <p className="watchlist-error">{forecastError}</p>}
      {forecastLoading && (
        <p>Fetching live prices and predicting the next 7 days...</p>
      )}

      {/* NEW: forecast chart */}
      {forecastData && okTickers.length > 0 && (
        <div className="forecast-section">
          <div className="forecast-header">
            <div>
              <h3>Price History &amp; 7-Day Forecast</h3>
              <p>Solid line = actual closing price · Dashed line = predicted</p>
            </div>

            <label className="forecast-toggle">
              <input
                type="checkbox"
                checked={showPercent}
                onChange={(e) => setShowPercent(e.target.checked)}
              />
              Compare as % change
            </label>
          </div>

          <div className="forecast-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={chartRows}
                margin={{ top: 15, right: 25, left: 10, bottom: 10 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(d) =>
                    new Date(d + "T00:00:00").toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "short"
                    })
                  }
                />
                <YAxis
                  domain={["auto", "auto"]}
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v) => (showPercent ? `${v}%` : `₹${v}`)}
                />
                <Tooltip
                  labelFormatter={(d) => `Date: ${d}`}
                  formatter={(value, name) => [
                    showPercent ? `${value}%` : formatPrice(value),
                    name
                  ]}
                />
                <Legend />

                {okTickers.map((t, i) => {
                  const color = LINE_COLORS[i % LINE_COLORS.length];
                  return [
                    <Line
                      key={t}
                      type="monotone"
                      dataKey={t}
                      name={t}
                      stroke={color}
                      strokeWidth={2.5}
                      dot={false}
                      connectNulls
                    />,
                    <Line
                      key={`${t}__f`}
                      type="monotone"
                      dataKey={`${t}__f`}
                      name={`${t} forecast`}
                      stroke={color}
                      strokeWidth={2.5}
                      strokeDasharray="6 4"
                      dot={{ r: 3 }}
                      legendType="none"
                      connectNulls
                    />
                  ];
                })}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Summary cards: where each stock is expected to be on day 7 */}
          <div className="forecast-summary">
            {okTickers.map((t) => {
              const d = forecastData[t];
              const day7 = d.forecast[d.forecast.length - 1];
              const pct = (day7.close / d.last_close - 1) * 100;
              return (
                <div className="forecast-card" key={t}>
                  <span className="forecast-card-ticker">{t}</span>
                  <p>Last close: {formatPrice(d.last_close)}</p>
                  <p>Day 7 estimate: {formatPrice(day7.close)}</p>
                  <strong className={pct >= 0 ? "fc-up" : "fc-down"}>
                    {pct >= 0 ? "+" : ""}
                    {pct.toFixed(2)}%
                  </strong>
                </div>
              );
            })}
          </div>

          {failed.length > 0 && (
            <p className="watchlist-error">
              Could not forecast:{" "}
              {failed.map((t) => `${t} (${forecastData[t].error})`).join(", ")}
            </p>
          )}

          <p className="chart-note">
            Forecasts are model estimates based on historical price patterns,
            not financial advice. Actual prices may differ significantly.
          </p>
        </div>
      )}
    </div>
  );
}

export default Watchlist;