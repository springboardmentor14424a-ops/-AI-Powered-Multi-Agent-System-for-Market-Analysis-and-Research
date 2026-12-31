import { Link } from 'react-router-dom'

const APP_NAME = 'Multi-Agent Stock Analyst'

const AGENTS = [
  {
    name: 'Fundamental Analysis',
    role: 'Financials & Valuation',
    detail:
      'YoY revenue and earnings growth, profitability margins, P/E, P/B, ROE, debt-to-equity, 4-period history, peer comparison, and missing-data flags.',
    endpoint: 'GET /fundamental/{ticker}',
  },
  {
    name: 'Technical Analysis',
    role: 'Trend, Momentum & Forecast',
    detail:
      'SMA (20/50/200), EMA (12/20/26/50), Wilder RSI, MACD, 20-day annualized volatility, 12 technical conditions, and 1W-1M uncertainty bands.',
    endpoint: 'GET /stocks/{ticker}/technical',
  },
  {
    name: 'News & Sentiment',
    role: 'Headlines & Corporate Events',
    detail:
      'Yahoo Finance news with source links and dates, sentiment classification, corporate event highlights, and conflicting-report detection.',
    endpoint: 'GET /news/{ticker}',
  },
  {
    name: 'Risk Analysis',
    role: 'Drawdown & Cross-Agent Conflicts',
    detail:
      'Maximum drawdown, volatility scoring, balance-sheet and sector risk flags, cross-agent conflict detection, and 1-month scenarios.',
    endpoint: 'GET /risk/{ticker}',
  },
]

const MARKETS = [
  { code: 'NSE', name: 'National Stock Exchange of India' },
  { code: 'BSE', name: 'BSE Ltd., Mumbai' },
  { code: 'NASDAQ', name: 'NASDAQ Global Select' },
  { code: 'NYSE', name: 'New York Stock Exchange' },
]

export default function Landing() {
  return (
    <div className="min-h-screen bg-[var(--color-paper)] text-[var(--color-ink)]">
      <header className="bg-[var(--color-paper-2)] border-b border-[var(--color-rule)]">
        <nav className="nt-container flex items-center justify-between py-3.5 gap-3">
          <span className="text-sm sm:text-base font-semibold text-[var(--color-ink)] truncate">
            {APP_NAME}
          </span>
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <Link to="/login" className="nt-btn py-1.5 px-3">
              Sign In
            </Link>
            <Link to="/register" className="nt-btn nt-btn--primary py-1.5 px-3">
              Sign Up
            </Link>
          </div>
        </nav>
      </header>

      <main>
        <section className="nt-container py-12 lg:py-16">
          <div className="grid gap-10 lg:grid-cols-12 items-start">
            <div className="lg:col-span-5 min-w-0">
              <h1 className="text-3xl sm:text-4xl font-bold leading-tight tracking-tight text-[var(--color-ink)]">
                Traceable stock research from four specialist agents
              </h1>
              <p className="mt-4 text-base text-[var(--color-muted)]">
                Analyze fundamentals, price trends, news sentiment, and downside risk with verifiable Yahoo Finance sources and exportable reports.
              </p>
              <div className="mt-7 flex flex-wrap items-center gap-3">
                <Link to="/register" className="nt-btn nt-btn--primary">
                  Open Research Workspace
                </Link>
                <Link to="/login" className="nt-btn">
                  Sign In
                </Link>
              </div>
            </div>

            <div className="lg:col-span-7 min-w-0">
              <div className="nt-panel p-5">
                <div className="border-b border-[var(--color-rule)] pb-3 flex items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[var(--color-ink)]">
                    Multi-Agent Pipeline
                  </h2>
                  <span className="nt-num text-xs text-[var(--color-accent)] font-medium">
                    LangGraph Supervisor
                  </span>
                </div>
                <div className="hidden sm:block mt-2">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--color-rule-2)] text-left text-xs text-[var(--color-muted)]">
                        <th className="py-2 pr-3 font-medium">Agent</th>
                        <th className="py-2 pr-3 font-medium">Scope</th>
                        <th className="py-2 font-medium text-right">Endpoint</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-rule)]">
                      {AGENTS.map((a) => (
                        <tr key={a.name}>
                          <td className="py-2.5 pr-3 font-medium text-[var(--color-ink)]">{a.name}</td>
                          <td className="py-2.5 pr-3 text-[var(--color-muted)]">{a.role}</td>
                          <td className="py-2.5 nt-num text-xs text-right text-[var(--color-accent)]">
                            {a.endpoint}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <ul className="sm:hidden mt-2 divide-y divide-[var(--color-rule)]">
                  {AGENTS.map((a) => (
                    <li key={a.name} className="py-2.5 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium text-[var(--color-ink)]">{a.name}</span>
                        <span className="text-xs text-[var(--color-muted)]">{a.role}</span>
                      </div>
                      <p className="nt-num text-xs text-[var(--color-accent)]">{a.endpoint}</p>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section className="border-t border-[var(--color-rule)] bg-[var(--color-paper-2)]/40 py-14">
          <div className="nt-container">
            <div className="border-b border-[var(--color-rule)] pb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-xl sm:text-2xl font-semibold text-[var(--color-ink)]">
                Specialist Agent Capabilities
              </h2>
              <span className="text-sm text-[var(--color-muted)]">
                Facts, calculated metrics, and model signals separated in every report
              </span>
            </div>

            <div className="mt-6 grid gap-5 sm:grid-cols-2">
              {AGENTS.map((agent) => (
                <div key={agent.name} className="nt-panel p-5 flex flex-col justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-[var(--color-rule)] pb-2">
                      <h3 className="text-lg font-semibold text-[var(--color-ink)]">{agent.name}</h3>
                      <span className="text-xs text-[var(--color-accent)] font-medium">
                        {agent.role}
                      </span>
                    </div>
                    <p className="mt-3 text-sm text-[var(--color-muted)] leading-relaxed">
                      {agent.detail}
                    </p>
                  </div>
                  <p className="nt-num text-xs text-[var(--color-ink-2)]">{agent.endpoint}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="nt-container py-14">
          <div className="grid gap-8 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <h2 className="text-xl sm:text-2xl font-semibold text-[var(--color-ink)] border-b border-[var(--color-rule)] pb-2.5">
                Workflow &amp; Output Guarantees
              </h2>
              <ol className="mt-4 divide-y divide-[var(--color-rule)] text-sm">
                <li className="py-3">
                  <span className="nt-num font-semibold text-[var(--color-accent)] mr-3">01</span>
                  <span className="font-semibold text-[var(--color-ink)]">Parallel Data &amp; Analysis: </span>
                  <span className="text-[var(--color-muted)]">
                    Fundamental, Technical, and News agents run concurrently with bounded retries.
                  </span>
                </li>
                <li className="py-3">
                  <span className="nt-num font-semibold text-[var(--color-accent)] mr-3">02</span>
                  <span className="font-semibold text-[var(--color-ink)]">Cross-Agent Risk &amp; Conflicts: </span>
                  <span className="text-[var(--color-muted)]">
                    Risk Analysis evaluates drawdown, volatility, and disagreements across all three agents.
                  </span>
                </li>
                <li className="py-3">
                  <span className="nt-num font-semibold text-[var(--color-accent)] mr-3">03</span>
                  <span className="font-semibold text-[var(--color-ink)]">Customizable Report Export: </span>
                  <span className="text-[var(--color-muted)]">
                    Choose report headings and export cleanly to Markdown or PDF with source timestamps.
                  </span>
                </li>
              </ol>
            </div>

            <div className="lg:col-span-5">
              <div className="nt-panel p-5">
                <h2 className="text-lg font-semibold text-[var(--color-ink)] border-b border-[var(--color-rule)] pb-2">
                  Supported Exchanges
                </h2>
                <table className="w-full text-sm mt-2">
                  <tbody className="divide-y divide-[var(--color-rule)]">
                    {MARKETS.map((m) => (
                      <tr key={m.code}>
                        <td className="py-2.5 text-[var(--color-ink-2)]">{m.name}</td>
                        <td className="py-2.5 nt-num text-right font-medium text-[var(--color-accent)]">
                          {m.code}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="bg-[var(--color-paper-2)] border-t border-[var(--color-rule)] py-6">
        <div className="nt-container flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-[var(--color-muted)]">
          <span className="font-semibold text-[var(--color-ink)]">{APP_NAME}</span>
          <span>
            Historical indicators, ML signals, and scenarios are for research only and do not constitute financial advice.
          </span>
        </div>
      </footer>
    </div>
  )
}
