import React from "react";
import { Link } from "react-router-dom";

export function CandlestickLogoMark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      {/* Bullish candle (left) */}
      <line x1="5.5" y1="11" x2="5.5" y2="20" stroke="#10b981" strokeWidth="1.8" strokeLinecap="round" />
      <rect x="4" y="13" width="3" height="5" rx="0.75" fill="#10b981" />

      {/* Pullback candle (center) */}
      <line x1="12" y1="7" x2="12" y2="17" stroke="#f43f5e" strokeWidth="1.8" strokeLinecap="round" />
      <rect x="10.5" y="9.5" width="3" height="5" rx="0.75" fill="#f43f5e" />

      {/* Breakout bullish candle (right) */}
      <line x1="18.5" y1="3.5" x2="18.5" y2="14.5" stroke="#10b981" strokeWidth="1.8" strokeLinecap="round" />
      <rect x="17" y="6" width="3" height="6.5" rx="0.75" fill="#10b981" />
    </svg>
  );
}

export default function Logo() {
  return (
    <Link to="/" className="logo brand-logo-link" aria-label="Stock Analyst home">
      <div className="brand-logo-mark">
        <CandlestickLogoMark />
      </div>
      <div className="logo-text-stack">
        <span className="logo-title">Stock Analyst</span>
        <span className="logo-badge">Multi-Agent AI Platform</span>
      </div>
    </Link>
  );
}
