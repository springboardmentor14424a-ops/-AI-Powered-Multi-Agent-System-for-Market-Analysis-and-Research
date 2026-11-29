import React from "react";
import { Link } from "react-router-dom";

export default function Logo() {
  return (
    <Link to="/" className="logo brand-logo-link" aria-label="Stock Analyst home">
      <div className="brand-logo-mark">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M3 17L9 11L13 15L21 7" stroke="#10b981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="21" cy="7" r="2.5" fill="#10b981" />
        </svg>
      </div>
      <div className="logo-text-stack">
        <span className="logo-title">Stock Analyst</span>
        <span className="logo-badge">Multi-Agent AI Platform</span>
      </div>
    </Link>
  );
}
