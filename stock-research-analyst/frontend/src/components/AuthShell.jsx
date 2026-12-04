import { Logo } from "./ui.jsx";

const FEATURES = [
  "Search NSE, BSE, NASDAQ and NYSE stocks",
  "Daily OHLCV prices, profiles and financial statements",
  "Ratios, profitability and debt stability analysis",
  "Peer comparison and data-quality checks",
];

// Two-column layout used by the login and register pages.
export default function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <aside className="relative hidden flex-col justify-between overflow-hidden border-r border-ink-600/60 p-12 lg:flex">
        <div className="pointer-events-none absolute -left-24 top-1/3 h-80 w-80 animate-pulse-glow rounded-full bg-neon-400/10 blur-3xl" />
        <Logo />
        <div className="relative space-y-6">
          <h2 className="text-4xl font-extrabold leading-tight">
            Research stocks with <span className="gradient-text">multi-agent</span> precision.
          </h2>
          <ul className="space-y-3 text-ink-200">
            {FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-3 transition-transform duration-200 hover:translate-x-1">
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-neon-400 shadow-glow-sm" />
                {f}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-ink-400">Data from Yahoo Finance · For education only, not investment advice.</p>
      </aside>

      <main className="flex items-center justify-center p-6">
        <div className="card w-full max-w-md space-y-5">
          <Logo className="lg:hidden" />
          <div>
            <h1 className="text-2xl font-bold">{title}</h1>
            <p className="text-sm text-ink-300">{subtitle}</p>
          </div>
          {children}
          {footer && <p className="text-center text-sm text-ink-300">{footer}</p>}
        </div>
      </main>
    </div>
  );
}
