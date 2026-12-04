import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import AuthLayout from "../components/AuthLayout";
import Field from "../components/Field";
import { PASSWORD_RULES, validatePasswordStrength } from "../utils/passwordRules";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";

  const [checkingToken, setCheckingToken] = useState(true);
  const [tokenValid, setTokenValid] = useState(false);
  const [tokenError, setTokenError] = useState("");

  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errors, setErrors] = useState<{ password?: string; confirm_password?: string }>({});
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [resetDone, setResetDone] = useState(false);

  useEffect(() => {
    if (!token || token.length < 16) {
      setTokenValid(false);
      setTokenError("This password reset link is invalid or incomplete.");
      setCheckingToken(false);
      return;
    }

    let active = true;
    setCheckingToken(true);
    api<{ valid: boolean }>(`/auth/reset-password/validate?token=${encodeURIComponent(token)}`)
      .then(() => {
        if (active) {
          setTokenValid(true);
          setTokenError("");
        }
      })
      .catch((err: any) => {
        if (active) {
          setTokenValid(false);
          setTokenError(err?.message || "This password reset link is invalid or has expired.");
        }
      })
      .finally(() => {
        if (active) setCheckingToken(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError("");
    const nextErrors: { password?: string; confirm_password?: string } = {};
    const pwErr = validatePasswordStrength(password);
    if (pwErr) nextErrors.password = pwErr;
    if (confirmPassword !== password) nextErrors.confirm_password = "Passwords do not match.";
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    setSubmitting(true);
    try {
      await api("/auth/reset-password", {
        method: "POST",
        body: {
          token,
          password,
          confirm_password: confirmPassword,
        },
      });
      setResetDone(true);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setFormError(err.message);
      } else {
        setFormError(err?.message || "Failed to reset password.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (resetDone) {
    return (
      <AuthLayout
        title="Password Updated"
        subtitle="Your account credentials have been updated."
        footer={
          <div className="auth-footer-prompt">
            Ready? <Link to="/login">Sign in now</Link>
          </div>
        }
      >
        <div className="alert alert-success" role="status">
          Your password has been reset. You can now sign in with your new password.
        </div>
        <Link className="btn btn-primary btn-block" to="/login">
          Proceed to Sign In
        </Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Set New Password"
      subtitle="Choose a strong new password for your Stock Analyst account."
      footer={
        <div className="auth-footer-prompt">
          Back to <Link to="/login">Sign In</Link>
        </div>
      }
    >
      {checkingToken ? (
        <p className="loading-text">Verifying your password reset link…</p>
      ) : !tokenValid ? (
        <div className="forgot-result-box">
          <div className="alert alert-error" role="alert">
            {tokenError}
          </div>
          <Link className="btn btn-primary btn-block" to="/forgot-password">
            Request a New Reset Link
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate>
          {formError && (
            <div className="alert alert-error" role="alert">
              {formError}
            </div>
          )}

          <Field
            id="password"
            label="New Password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              if (errors.password) setErrors((er) => ({ ...er, password: undefined }));
            }}
            error={errors.password}
          />

          <ul className="password-rules" aria-label="Password rules">
            {PASSWORD_RULES.map(([label, ok]) => {
              const passed = ok(password);
              return (
                <li key={label} className={passed ? "rule-pass" : "rule-fail"}>
                  <span className="rule-bullet">{passed ? "✓" : "○"}</span> {label}
                </li>
              );
            })}
          </ul>

          <Field
            id="confirm_password"
            label="Confirm New Password"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => {
              setConfirmPassword(e.target.value);
              if (errors.confirm_password) setErrors((er) => ({ ...er, confirm_password: undefined }));
            }}
            error={errors.confirm_password}
          />

          <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
            {submitting ? "Updating Password…" : "Reset Password"}
          </button>
        </form>
      )}
    </AuthLayout>
  );
}
