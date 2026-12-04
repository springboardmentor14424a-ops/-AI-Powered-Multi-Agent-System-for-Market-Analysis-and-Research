export function Logo({ className = "" }) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <span className="grid h-9 w-9 place-items-center rounded-lg border border-neon-400/60 bg-ink-900 shadow-glow-sm">
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-neon-400" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M3 17l5-6 4 3 6-8" />
          <path d="M14 6h4v4" />
        </svg>
      </span>
      <span className="text-lg font-bold tracking-tight">
        Stock<span className="gradient-text">Analyst</span>
      </span>
    </div>
  );
}

export function Spinner({ label = "Loading…" }) {
  return (
    <div className="flex items-center gap-3 py-4 text-sm text-ink-300" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-ink-500 border-t-neon-400 shadow-glow-sm" />
      {label}
    </div>
  );
}

const ALERT_STYLES = {
  error: "border-red-400/40 bg-red-400/10 text-red-300",
  success: "border-neon-400/40 bg-neon-400/10 text-neon-300",
  warn: "border-amber-400/40 bg-amber-400/10 text-amber-300",
  info: "border-ink-500 bg-ink-800/80 text-ink-200",
};

export function Alert({ type = "error", children }) {
  if (!children) return null;
  return (
    <p role={type === "error" ? "alert" : "status"} className={`animate-fade-in rounded-lg border p-3 text-sm ${ALERT_STYLES[type]}`}>
      {children}
    </p>
  );
}

export function Empty({ children }) {
  return <p className="rounded-lg border border-dashed border-ink-500 p-6 text-center text-sm text-ink-300">{children}</p>;
}
