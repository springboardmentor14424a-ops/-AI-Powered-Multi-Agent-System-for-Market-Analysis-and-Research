import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import AuthLayout from "../components/AuthLayout";
import Field from "../components/Field";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface ForgotResponse {
  message: string;
  dev_reset_url?: string | null;
}

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ForgotResponse | null>(null);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const trimmed = email.trim();
    if (!EMAIL_RE.test(trimmed)) {
      setError("Enter a valid email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await api<ForgotResponse>("/auth/forgot-password", {
        method: "POST",
        body: { email: trimmed },
      });
      setResult(res);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setError(err.status === 422 ? "Enter a valid email address." : err.message);
      } else {
        setError(err?.message || "Failed to request a password reset.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  let devRelativePath: string | null = null;
  if (result?.dev_reset_url) {
    try {
      const u = new URL(result.dev_reset_url);
      devRelativePath = `${u.pathname}${u.search}`;
    } catch {
      devRelativePath = result.dev_reset_url;
    }
  }

  return (
    <AuthLayout
      title="Forgot Your Password?"
      subtitle="Enter your registered email address to get a one-time password reset link."
      footer={
        <div className="auth-footer-prompt">
          Remembered your password? <Link to="/login">Back to Sign In</Link>
        </div>
      }
    >
      {result ? (
        <div className="forgot-result-box">
          <div className="alert alert-success" role="status">
            {result.message}
          </div>

          {devRelativePath && (
            <div className="dev-reset-card">
              <div className="dev-reset-title">Local Dev Mode (No SMTP Configured)</div>
              <p className="dev-reset-desc">
                Use this one-time link (valid for 30 minutes) to set a new password:
              </p>
              <Link className="btn btn-primary btn-block" to={devRelativePath}>
                Open Password Reset Page →
              </Link>
            </div>
          )}

          <button
            type="button"
            className="btn btn-ghost btn-block"
            onClick={() => {
              setResult(null);
              setError("");
            }}
          >
            Try another email
          </button>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate>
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
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              setError("");
            }}
          />

          <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
            {submitting ? "Generating Reset Link…" : "Send Reset Link"}
          </button>
        </form>
      )}
    </AuthLayout>
  );
}
