import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import Logo from "../components/Logo";
import { ThemeToggle } from "../components/ThemeToggle";
import { IconActivity, IconBarChart, IconCpu, IconShield, IconTrendingUp } from "../components/Icons";

const AGENTS = [
  {
    name: "Fundamental Agent",
    tag: "Valuation & Statements",
    icon: <IconBarChart size={20} className="agent-card-icon" />,
    text: "Analyzes revenue growth, operating margins, ROE, ROA, debt solvency, P/E & P/B ratios, multi-year historical trends, and peer medians.",
  },
  {
    name: "Technical Agent",
    tag: "Momentum & Channels",
    icon: <IconTrendingUp size={20} className="agent-card-icon" />,
    text: "Calculates moving averages (SMA 20/50/200, EMA 12/26/50), RSI momentum, MACD signals, and price trend dynamics.",
  },
  {
    name: "Risk & Solvency Agent",
    tag: "Downside Volatility",
    icon: <IconShield size={20} className="agent-card-icon" />,
    text: "Evaluates liabilities-to-assets, debt-to-equity leverage, historical drawdowns, and stresses downside financial scenarios.",
  },
  {
    name: "Sentiment Agent",
    tag: "Filings & Narrative",
    icon: <IconCpu size={20} className="agent-card-icon" />,
    text: "Parses corporate announcements, quarterly earnings summaries, and regulatory disclosures for forward guidance tone.",
  },
];

export default function Landing() {
  const { user, loading } = useAuth();

  return (
    <div className="landing-page">
      <header className="landing-nav-header">
        <div className="landing-nav-container">
          <Logo />
          <nav className="landing-nav-actions" aria-label="Account">
            <div className="nav-btn-group">
              <ThemeToggle />
              {loading ? null : user ? (
                <Link className="btn btn-primary" to="/dashboard">
                  Launch Workspace →
                </Link>
              ) : (
                <>
                  <Link className="btn btn-ghost" to="/login">
                    Sign In
                  </Link>
                  <Link className="btn btn-primary" to="/register">
                    Get Started Free
                  </Link>
                </>
              )}
            </div>
          </nav>
        </div>
      </header>

      <main className="landing-main">
        <section className="landing-hero">
          <div className="platform-pill-badge">
            <span className="pill-dot" />
            <span>Multi-Agent Financial Intelligence Platform</span>
          </div>

          <h1 className="hero-main-title">
            Autonomous AI Agents Researching Equities <span className="text-emerald">In Real Time.</span>
          </h1>

          <p className="hero-subtitle">
            A four-agent cognitive framework evaluating fundamental financial statements, technical price momentum, downside solvency risk, and corporate filings across NSE, BSE, and US markets.
          </p>

          <div className="hero-cta-group">
            {user ? (
              <Link className="btn btn-primary btn-lg" to="/dashboard">
                Open Stock Analyst Console →
              </Link>
            ) : (
              <div className="hero-btn-row">
                <Link className="btn btn-primary btn-lg" to="/register">
                  Start Researching Free
                </Link>
                <Link className="btn btn-secondary btn-lg" to="/login">
                  Existing User Login
                </Link>
              </div>
            )}
          </div>
        </section>

        <section className="landing-matrix-section">
          <div className="matrix-title-centered">
            <span className="matrix-eyebrow">The Multi-Agent Cognitive Matrix</span>
            <h2 className="matrix-heading">Four Specialized Financial Agents Working Synchronously</h2>
          </div>

          <div className="matrix-cards-grid">
            {AGENTS.map((ag) => (
              <div key={ag.name} className="matrix-agent-card">
                <div className="matrix-card-top">
                  <div className="matrix-icon-wrapper">{ag.icon}</div>
                  <span className="matrix-agent-tag">{ag.tag}</span>
                </div>
                <h3 className="matrix-agent-name">{ag.name}</h3>
                <p className="matrix-agent-desc">{ag.text}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
