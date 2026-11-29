import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import AuthLayout from "../components/AuthLayout";
import Field from "../components/Field";
import SocialButtons from "../components/SocialButtons";

const RULES: [string, (p: string) => boolean][] = [
  ["At least 8 characters", (p) => p.length >= 8],
  ["A lowercase letter", (p) => /[a-z]/.test(p)],
  ["An uppercase letter", (p) => /[A-Z]/.test(p)],
  ["A number", (p) => /\d/.test(p)],
  ["A special character (! @ # $ %)", (p) => /[^A-Za-z0-9\s]/.test(p)],
];

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validate(f: { full_name: string; email: string; password: string; confirm_password: string }) {
  const e: Record<string, string> = {};
  if (f.full_name.trim().length < 2) e.full_name = "Enter your full legal name.";
  if (!EMAIL_RE.test(f.email.trim())) e.email = "Enter a valid email address.";
  if (!RULES.every(([, ok]) => ok(f.password))) {
    e.password = "Password does not meet the security requirements below.";
  } else if (new TextEncoder().encode(f.password).length > 72) {
    e.password = "Password must be at most 72 bytes long.";
  }
  if (f.confirm_password !== f.password) e.confirm_password = "Passwords do not match.";
  return e;
}

export default function Register() {
  const { register } = useAuth();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm_password: "",
  });
  const [errors, setErrors] = useState<Record<string, string | undefined>>({});
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [registeredName, setRegisteredName] = useState<string | null>(null);

  const onChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setForm((f) => ({ ...f, [name]: value }));
    if (errors[name]) setErrors((er) => ({ ...er, [name]: undefined }));
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError("");
    const clientErrors = validate(form);
    if (Object.keys(clientErrors).length > 0) {
      setErrors(clientErrors);
      return;
    }
    setSubmitting(true);
    try {
      const res = await register({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
      });
      setRegisteredName(res.user?.full_name || form.full_name);
    } catch (err: any) {
      if (err instanceof ApiError) {
        if (err.status === 409) setErrors({ email: err.message });
        else setFormError(err.message);
      } else {
        setFormError(err.message || "Failed to create account.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (registeredName) {
    return (
      <AuthLayout
        title="Account Created"
        subtitle="Your research profile is ready."
        footer={
          <div className="auth-footer-prompt">
            Already confirmed? <Link to="/login">Sign in now</Link>
          </div>
        }
      >
        <div className="alert alert-success" role="status">
          Welcome to Stock Analyst, <strong>{registeredName}</strong>. You can now sign in with your email and password.
        </div>
        <Link className="btn btn-primary btn-block" to="/login">
          Proceed to Sign In
        </Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Create Your Account"
      subtitle="Access multi-agent stock analytics and real-time intelligence."
      footer={
        <div className="auth-footer-prompt">
          Already have an account? <Link to="/login">Sign in here</Link>
        </div>
      }
    >
      <SocialButtons onNotice={setFormError} />
      <form onSubmit={onSubmit} noValidate>
        {formError && (
          <div className="alert alert-error" role="alert">
            {formError}
          </div>
        )}
        <Field
          id="full_name"
          label="Full Name"
          type="text"
          autoComplete="name"
          value={form.full_name}
          onChange={onChange}
          error={errors.full_name}
        />
        <Field
          id="email"
          label="Email Address"
          type="email"
          autoComplete="email"
          value={form.email}
          onChange={onChange}
          error={errors.email}
        />
        <Field
          id="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={onChange}
          error={errors.password}
        />

        <ul className="password-rules" aria-label="Password rules">
          {RULES.map(([label, ok]) => {
            const passed = ok(form.password);
            return (
              <li key={label} className={passed ? "rule-pass" : "rule-fail"}>
                <span className="rule-bullet">{passed ? "✓" : "○"}</span> {label}
              </li>
            );
          })}
        </ul>

        <Field
          id="confirm_password"
          label="Confirm Password"
          type="password"
          autoComplete="new-password"
          value={form.confirm_password}
          onChange={onChange}
          error={errors.confirm_password}
        />

        <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
          {submitting ? "Creating Account…" : "Create Account"}
        </button>
      </form>
    </AuthLayout>
  );
}
