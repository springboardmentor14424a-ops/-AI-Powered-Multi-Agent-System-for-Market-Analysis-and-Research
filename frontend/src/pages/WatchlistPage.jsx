import { Link } from 'react-router-dom'
import AppShell from '../components/AppShell'
import Watchlist from '../components/Watchlist'

export default function WatchlistPage() {
  return (
    <AppShell
      title="Watchlist"
      subtitle="Organize saved stocks across multiple watchlists, move tickers between lists, and launch research."
      actions={
        <Link to="/market" className="nt-btn nt-btn--primary">
          Search &amp; Research Stock
        </Link>
      }
    >
      <div className="max-w-4xl">
        <Watchlist />
      </div>
    </AppShell>
  )
}
