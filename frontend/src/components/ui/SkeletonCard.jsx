export default function SkeletonCard({ lines = 3, title }) {
  return (
    <div
      className="nt-panel p-6 space-y-4 animate-pulse"
      aria-busy="true"
      aria-label={title ? `Loading ${title}` : 'Loading content'}
    >
      <div className="flex items-center justify-between gap-4">
        <div className="h-5 w-48 rounded bg-[var(--color-paper-3)]" />
        <div className="h-6 w-24 rounded bg-[var(--color-paper-3)]" />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="h-16 rounded-lg bg-[var(--color-paper-3)]" />
        <div className="h-16 rounded-lg bg-[var(--color-paper-3)]" />
        <div className="h-16 rounded-lg bg-[var(--color-paper-3)]" />
      </div>
      <div className="space-y-2">
        {Array.from({ length: lines }).map((_, i) => (
          <div
            key={i}
            className="h-3.5 rounded bg-[var(--color-paper-3)]"
            style={{ width: `${92 - i * 12}%` }}
          />
        ))}
      </div>
    </div>
  )
}
