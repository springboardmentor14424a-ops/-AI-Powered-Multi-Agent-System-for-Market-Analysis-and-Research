import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api, { getErrorMessage } from '../api'

export default function Register() {
  const navigate = useNavigate()
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    confirm_password: '',
  })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    if (form.password !== form.confirm_password) {
      setError('Passwords do not match')
      return
    }
    setSubmitting(true)
    try {
      await api.post('/auth/register', form)
      navigate('/login', { state: { registered: true } })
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
          <h1 className="mt-1 text-2xl font-semibold text-[var(--color-ink)]">Create your account</h1>
        </div>

        {error && (
          <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-4 py-2 text-red-300 text-sm">
            {error}
          </p>
        )}

        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">Full name</label>
          <input
            name="full_name"
            value={form.full_name}
            onChange={handleChange}
            required
            className="nt-input w-full"
          />
        </div>
        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">Email</label>
          <input
            type="email"
            name="email"
            value={form.email}
            onChange={handleChange}
            required
            className="nt-input w-full"
          />
        </div>
        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">
            Password (min 8 characters)
          </label>
          <input
            type="password"
            name="password"
            value={form.password}
            onChange={handleChange}
            required
            className="nt-input w-full"
          />
        </div>
        <div>
          <label className="block mb-1 text-sm text-[var(--color-muted)]">Confirm password</label>
          <input
            type="password"
            name="confirm_password"
            value={form.confirm_password}
            onChange={handleChange}
            required
            className="nt-input w-full"
          />
        </div>

        <button type="submit" disabled={submitting} className="nt-btn nt-btn--primary w-full py-2.5">
          {submitting ? 'Creating account...' : 'Sign Up'}
        </button>

        <p className="text-sm text-[var(--color-muted)] text-center pt-1">
          Already have an account?{' '}
          <Link to="/login" className="nt-link font-medium">
            Sign In
          </Link>
        </p>
      </form>
    </main>
  )
}
