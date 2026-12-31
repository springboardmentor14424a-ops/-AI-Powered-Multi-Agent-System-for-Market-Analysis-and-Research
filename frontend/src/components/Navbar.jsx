import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const APP_NAME = 'Multi-Agent Stock Analyst'

export default function Navbar() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  function handleLogout() {
    logout()
    navigate('/')
  }

  const linkClass = (path) =>
    location.pathname === path
      ? 'text-sm font-medium text-[var(--color-accent)] border-b-2 border-[var(--color-accent)] pb-0.5'
      : 'text-sm font-medium text-[var(--color-muted)] hover:text-[var(--color-ink)] pb-0.5'

  return (
    <header className="bg-[var(--color-sheet)] border-b-2 border-[var(--color-ink)]">
      <nav className="hm-container flex items-center justify-between py-3.5 gap-4">
        <div className="flex items-center gap-6 min-w-0">
          <Link
            to="/dashboard"
            className="text-base font-semibold tracking-tight text-[var(--color-ink)] truncate"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            {APP_NAME}
          </Link>
          <div className="hidden sm:flex items-center gap-5" style={{ fontFamily: 'var(--font-display)' }}>
            <Link to="/dashboard" className={linkClass('/dashboard')}>
              Dashboard
            </Link>
            <Link to="/market" className={linkClass('/market')}>
              Market Research
            </Link>
          </div>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <span className="hidden sm:inline text-sm text-[var(--color-ink-2)] font-medium">
            {user?.full_name}
          </span>
          <button onClick={handleLogout} className="hm-btn py-1.5 px-3 text-xs">
            Log out
          </button>
        </div>
      </nav>
    </header>
  )
}
