import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import PriceModal from "./PriceModal.jsx";
import StockSearch from "./StockSearch.jsx";
import { Alert, Empty, Spinner } from "./ui.jsx";

export default function Watchlist({ prefs, onStartResearch }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [detailsFor, setDetailsFor] = useState(null);

  const load = useCallback(() => {
    api.getWatchlist().then(setItems).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);
  useEffect(load, [load]);

  async function add(stock) {
    setError("");
    setNotice("");
    try {
      await api.addToWatchlist({ ticker: stock.ticker, market: stock.market });
      setNotice(`${stock.ticker} added to your watchlist.`);
      load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function research(item) {
    setError("");
    setNotice("");
    try {
      await onStartResearch(item.ticker, item.market);
    } catch (e) {
      setError(e.message);
    }
  }

  async function remove(item) {
    setError("");
    setNotice("");
    try {
      await api.removeFromWatchlist(item.saved_stock_id);
      setItems((prev) => prev.filter((i) => i.saved_stock_id !== item.saved_stock_id));
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="space-y-6">
      <section className="card space-y-3">
        <h2 className="text-lg font-semibold">Add to watchlist</h2>
        <StockSearch defaultMarket={prefs?.market ?? "NASDAQ"} actionLabel="Add to Watchlist" onSelect={add} />
      </section>

      <section className="card space-y-3">
        <h2 className="text-lg font-semibold">Saved stocks</h2>
        <Alert>{error}</Alert>
        <Alert type="success">{notice}</Alert>
        {loading ? (
          <Spinner />
        ) : items.length === 0 ? (
          <Empty>Your watchlist is empty. Search above to add a stock.</Empty>
        ) : (
          <ul className="divide-y divide-ink-700">
            {items.map((i) => (
              <li key={i.saved_stock_id} className="row flex flex-wrap items-center justify-between gap-3 rounded-lg px-2 py-3">
                <div>
                  <p className="font-semibold">{i.company_name}</p>
                  <p className="text-xs text-ink-300"><span className="font-mono text-neon-300">{i.ticker}</span> · {i.market}</p>
                </div>
                <div className="flex gap-2">
                  <button className="btn-secondary" onClick={() => setDetailsFor(i)}>Details</button>
                  <button className="btn-secondary" onClick={() => research(i)}>Research</button>
                  <button className="btn-secondary btn-danger" onClick={() => remove(i)}>Remove</button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {detailsFor && (
        <PriceModal ticker={detailsFor.ticker} market={detailsFor.market} defaultPeriod={prefs?.analysis_period} onClose={() => setDetailsFor(null)} />
      )}
    </div>
  );
}
