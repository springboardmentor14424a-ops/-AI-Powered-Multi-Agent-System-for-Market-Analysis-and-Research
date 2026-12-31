import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getErrorMessage } from '../api'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login(email, password)
      navigate('/dashboard')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="min-h-screen bg-[var(--color-paper)] text-[var(--color-ink)] flex items-center justify-center px-4">
      <form onSubmit={handleSubmit} className="w-full max-w-md nt-panel p-8 space-y-4">
        <div>
          <Link to="/" className="nt-link text-xs font-medium">
            Stock Research Analyst
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-[var(--color-ink)]">Sign in</h1>
        </div>

        {location.state?.registered && (
          <p className="rounded-lg bg-emerald-500/10 border border-emerald-500/40 px-4 py-2 text-emerald-300 text-sm">
            Account created! Please sign in.
          </p>
        )}
        {error && (
          <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-4 py-2 text-red-300 text-sm">
            {error}
          </p>
        )}

        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">Email</label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="nt-input w-full"
          />
        </div>
        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            className="nt-input w-full"
          />
        </div>

        <button type="submit" disabled={submitting} className="nt-btn nt-btn--primary w-full py-2.5">
          {submitting ? 'Signing in...' : 'Sign In'}
        </button>

        <p className="text-sm text-[var(--color-muted)] text-center pt-1">
          New here?{' '}
          <Link to="/register" className="nt-link font-medium">
            Create an account
          </Link>
        </p>
      </form>
    </main>
  )
}
