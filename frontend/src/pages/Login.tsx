import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import AuthLayout from "../components/AuthLayout";
import Field from "../components/Field";
import SocialButtons from "../components/SocialButtons";

const SOCIAL_ERRORS: Record<string, string> = {
  signin_failed: "Sign-in with that provider didn't complete. Please try again.",
  provider_not_configured: "That sign-in method isn't configured on this environment.",
  email_exists: "An account with that email already exists. Sign in with your email and password.",
};

export default function Login() {
  const { login, expired } = useAuth();
  const [form, setForm] = useState({ email: "", password: "" });
  const [params] = useSearchParams();
  const [error, setError] = useState(SOCIAL_ERRORS[params.get("error") || ""] || "");
  const [submitting, setSubmitting] = useState(false);

  const onChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setForm((f) => ({ ...f, [e.target.name]: e.target.value }));
    setError("");
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.email.trim() || !form.password) {
      setError("Please enter your registered email address and password.");
      return;
    }
    setSubmitting(true);
    try {
      await login(form.email.trim(), form.password);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setError(err.status === 422 ? "Enter a valid email address." : err.message);
      } else {
        setError(err.message || "Failed to sign in.");
      }
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Sign In to Stock Analyst"
      subtitle="Access your multi-agent stock research workspace."
      footer={
        <div className="auth-footer-prompt">
          Don't have an account? <Link to="/register">Create an account</Link>
        </div>
      }
    >
      <SocialButtons onNotice={setError} />
      <form onSubmit={onSubmit} noValidate>
        {expired && !error && (
          <div className="alert alert-info" role="status">
            Your session has expired. Please sign in again.
          </div>
        )}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}
        <Field
          id="email"
          label="Email Address"
          type="email"
          autoComplete="email"
          value={form.email}
          onChange={onChange}
        />
        <Field
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          value={form.password}
          onChange={onChange}
        />
        <div className="auth-forgot-row">
          <Link to="/forgot-password" className="auth-forgot-link">
            Forgot password?
          </Link>
        </div>
        <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
          {submitting ? "Authenticating Session…" : "Sign In to Workspace"}
        </button>
      </form>
    </AuthLayout>
  );
}
