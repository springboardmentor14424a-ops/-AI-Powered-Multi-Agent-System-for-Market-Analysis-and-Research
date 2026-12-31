import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Home' },
  { to: '/market', label: 'Stock Research' },
  { to: '/watchlist', label: 'Watchlist' },
  { to: '/history', label: 'Research History' },
  { to: '/preferences', label: 'Preferences' },
]

export default function AppShell({ title, subtitle, actions, children }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [theme, setTheme] = useState(() => localStorage.getItem('ui_theme') || 'dark')

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('ui_theme', theme)
  }, [theme])

  function handleLogout() {
    logout()
    navigate('/')
  }

  const navContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-6">
        <Link
          to="/dashboard"
          onClick={() => setMobileOpen(false)}
          className="block border-b border-[var(--color-rule)] pb-4"
        >
          <span className="text-base font-semibold text-[var(--color-ink)] block">
            Stock Research Analyst
          </span>
          <span className="text-xs text-[var(--color-muted)] block mt-0.5">
            Multi-Agent Terminal
          </span>
        </Link>

        <nav aria-label="Main navigation" className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = location.pathname === item.to
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={`block rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-[var(--color-accent-soft)] text-[var(--color-accent)] border border-[var(--color-accent)]/30'
                    : 'text-[var(--color-ink-2)] hover:bg-[var(--color-paper-3)] hover:text-[var(--color-ink)] border border-transparent'
                }`}
              >
                {item.label}
              </Link>
            )
          })}
        </nav>
      </div>

      <div className="border-t border-[var(--color-rule)] pt-4 space-y-3">
        <div className="px-1 min-w-0">
          <p className="text-sm font-medium text-[var(--color-ink)] truncate">
            {user?.full_name || 'Analyst'}
          </p>
          <p className="text-xs text-[var(--color-muted)] truncate">{user?.email || ''}</p>
        </div>
        <button
          type="button"
          onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          className="nt-btn w-full text-xs"
        >
          {theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
        </button>
        <button type="button" onClick={handleLogout} className="nt-btn w-full text-xs">
          Log out
        </button>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-[var(--color-paper)] text-[var(--color-ink)] flex flex-col lg:flex-row">
      {/* Desktop Persistent Sidebar */}
      <aside className="hidden lg:block lg:w-60 lg:shrink-0 bg-[var(--color-paper-2)] border-r border-[var(--color-rule)] sticky top-0 h-screen">
        {navContent}
      </aside>

      {/* Mobile Top Bar & Collapsible Drawer */}
      <div className="lg:hidden bg-[var(--color-paper-2)] border-b border-[var(--color-rule)] px-4 py-3 flex items-center justify-between gap-3 sticky top-0 z-40">
        <Link to="/dashboard" className="text-sm font-semibold text-[var(--color-ink)] truncate">
          Stock Research Analyst
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen((o) => !o)}
          aria-expanded={mobileOpen}
          aria-label="Toggle navigation menu"
          className="nt-btn py-1.5 px-3 text-xs"
        >
          {mobileOpen ? 'Close' : 'Menu'}
        </button>
      </div>

      {mobileOpen && (
        <div className="lg:hidden bg-[var(--color-paper-2)] border-b border-[var(--color-rule)] z-30">
          {navContent}
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0">
        <main className="nt-container py-6 sm:py-8 space-y-6">
          {(title || actions) && (
            <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[var(--color-rule)] pb-5">
              <div className="min-w-0">
                {title && (
                  <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-[var(--color-ink)]">
                    {title}
                  </h1>
                )}
                {subtitle && (
                  <p className="mt-1 text-sm text-[var(--color-muted)]">{subtitle}</p>
                )}
              </div>
              {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
            </header>
          )}
          {children}
        </main>
      </div>
    </div>
  )
}
