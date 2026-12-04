import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import AuthShell from "../components/AuthShell.jsx";
import { Alert } from "../components/ui.jsx";

export default function Register() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", confirm_password: "" });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (form.password !== form.confirm_password) return setError("Passwords do not match.");
    setBusy(true);
    try {
      await api.register(form);
      setSuccess("Registration successful! Redirecting to sign in…");
      setTimeout(() => navigate("/login"), 1500);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your account"
      subtitle="Start researching stocks in minutes"
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-neon-400 hover:text-neon-300 hover:underline">Sign in</Link></>}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <Alert>{error}</Alert>
        <Alert type="success">{success}</Alert>
        <div>
          <label className="label" htmlFor="full_name">Full name</label>
          <input id="full_name" className="input" value={form.full_name} onChange={set("full_name")} required minLength={2} autoComplete="name" />
        </div>
        <div>
          <label className="label" htmlFor="email">Email address</label>
          <input id="email" type="email" className="input" value={form.email} onChange={set("email")} required autoComplete="email" />
        </div>
        <div>
          <label className="label" htmlFor="password">Password</label>
          <input id="password" type="password" className="input" value={form.password} onChange={set("password")} required minLength={8} autoComplete="new-password" />
          <p className="mt-1 text-xs text-ink-400">At least 8 characters, with a letter and a number.</p>
        </div>
        <div>
          <label className="label" htmlFor="confirm_password">Confirm password</label>
          <input id="confirm_password" type="password" className="input" value={form.confirm_password} onChange={set("confirm_password")} required autoComplete="new-password" />
        </div>
        <button className="btn w-full" disabled={busy || !!success}>{busy ? "Creating account…" : "Register"}</button>
      </form>
    </AuthShell>
  );
}
