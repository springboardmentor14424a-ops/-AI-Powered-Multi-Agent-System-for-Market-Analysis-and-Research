import React, { useMemo, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useResearch } from "../context/ResearchContext";

function safeParseUser() {
  try {
    const raw = localStorage.getItem("user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function DashboardIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </svg>
  );
}

function ResearchIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="M16 16l4.5 4.5" strokeLinecap="round" />
      <path d="M8.5 12l2-2 1.8 1.8 2.2-2.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function FundamentalIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <path d="M12 3v18M5 8h14" strokeLinecap="round" />
      <path d="M7 8l-3 6h6l-3-6zM17 8l-3 6h6l-3-6z" strokeLinejoin="round" />
      <path d="M8 21h8" strokeLinecap="round" />
    </svg>
  );
}

function TechnicalIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <path d="M3 13h4l2.2-6 3.6 11 2.4-5H21" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function NewsIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M7 8h10M7 12h10M7 16h6" strokeLinecap="round" />
    </svg>
  );
}

function RiskIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <path d="M12 3l8 3.5v5.5c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V6.5L12 3z" strokeLinejoin="round" />
      <path d="M12 8v4M12 15.5h.01" strokeLinecap="round" />
    </svg>
  );
}

function ReportIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6z" strokeLinejoin="round" />
      <path d="M14 3v6h6M8 13h8M8 17h5" strokeLinecap="round" />
    </svg>
  );
}

function SettingsIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <circle cx="12" cy="12" r="3" />
      <path
        d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function ProfileIcon({ className = "w-4 h-4 shrink-0" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className}>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c0-3.5 3.6-6 8-6s8 2.5 8 6" strokeLinecap="round" />
    </svg>
  );
}

const AGENT_LINKS = [
  { label: "Fundamental Agent", path: "/agents/fundamental", badge: "M3", Icon: FundamentalIcon },
  { label: "Technical Agent", path: "/agents/technical", badge: "M4", Icon: TechnicalIcon },
  { label: "News & Sentiment", path: "/agents/news", badge: "M5", Icon: NewsIcon },
  { label: "Risk & Scenarios", path: "/agents/risk", badge: "M6", Icon: RiskIcon },
  { label: "Report & Supervisor", path: "/agents/report", badge: "CIO", Icon: ReportIcon },
];

export default function Sidebar({ onOpenSettings, onOpenProfile }) {
  const navigate = useNavigate();
  const [agentsOpen, setAgentsOpen] = useState(true);
  const { activeTaskId, selectedTicker, selectedMarket } = useResearch();

  const user = useMemo(() => safeParseUser(), []);
  const displayName =
    user?.full_name || user?.name || (user?.email ? String(user.email).split("@")[0] : "Analyst");
  const displayEmail = user?.email || "analyst@raistock.local";
  const initials =
    String(displayName)
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() || "")
      .join("") || "RA";

  const withTaskQuery = (path) =>
    activeTaskId ? `${path}?taskId=${encodeURIComponent(activeTaskId)}` : path;

  const navItemClass = ({ isActive }) =>
    `flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
      isActive
        ? "bg-[#121432] text-[#F5D793] border border-[#E6C27A]/40"
        : "text-[#E0E1EE]/80 hover:bg-[#121432]/60 hover:text-[#E6C27A]"
    }`;

  return (
    <aside className="w-64 shrink-0 bg-[#0E1029] border-r border-[#1E224A] flex flex-col justify-between p-4 min-h-screen">
      <div>
        {/* Brand Header */}
        <div className="flex items-center gap-3 px-2 pb-5 mb-5 border-b border-[#1E224A]">
          <img
            src="/logo.jpg"
            alt="Equity Research Logo"
            className="w-9 h-9 rounded-lg object-cover border border-[#E6C27A]/40"
          />
          <div>
            <h1 className="font-display text-base font-semibold text-[#F5D793] leading-tight">
              R-AIstock
            </h1>
            <p className="text-[11px] text-[#E0E1EE]/60">Multi-Agent Equity Research</p>
          </div>
        </div>

        {/* Active Context Pill */}
        <div className="mb-5 px-3 py-2 rounded-xl bg-[#06071A] border border-[#1E224A] text-xs">
          <span className="text-[#E0E1EE]/50 block">Active Context</span>
          <span className="text-[#E6C27A] font-semibold">
            {selectedTicker} • {selectedMarket}
          </span>
        </div>

        {/* Primary Links */}
        <nav className="space-y-1.5">
          <NavLink to="/dashboard" className={navItemClass}>
            <span className="flex items-center gap-2.5 min-w-0">
              <DashboardIcon className="w-4 h-4 shrink-0 text-[#E6C27A]" />
              <span className="truncate">Overview Dashboard</span>
            </span>
          </NavLink>

          <NavLink to={withTaskQuery("/research")} className={navItemClass}>
            <span className="flex items-center gap-2.5 min-w-0">
              <ResearchIcon className="w-4 h-4 shrink-0 text-[#E6C27A]" />
              <span className="truncate">Stock Research</span>
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#E6C27A]/15 text-[#E6C27A]">
              M2
            </span>
          </NavLink>

          {/* Collapsible Agents Section */}
          <div className="pt-3">
            <button
              type="button"
              onClick={() => setAgentsOpen((prev) => !prev)}
              className="w-full flex items-center justify-between px-3 py-2 text-xs font-semibold uppercase tracking-wider text-[#E6C27A]/90 hover:text-[#F5D793]"
            >
              <span>Agents</span>
              <span>{agentsOpen ? "▾" : "▸"}</span>
            </button>

            {agentsOpen && (
              <div className="mt-1 space-y-1 pl-2 border-l border-[#1E224A] ml-2">
                {AGENT_LINKS.map(({ label, path, badge, Icon }) => (
                  <NavLink key={path} to={withTaskQuery(path)} className={navItemClass}>
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon className="w-4 h-4 shrink-0 text-[#E6C27A]/85" />
                      <span className="truncate">{label}</span>
                    </span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#06071A] text-[#E0E1EE]/70 border border-[#1E224A]">
                      {badge}
                    </span>
                  </NavLink>
                ))}
              </div>
            )}
          </div>

          {/* Settings Link */}
          <div className="pt-2">
            <NavLink
              to="/settings"
              onClick={(e) => {
                if (typeof onOpenSettings === "function") {
                  e.preventDefault();
                  onOpenSettings();
                }
              }}
              className={navItemClass}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <SettingsIcon className="w-4 h-4 shrink-0 text-[#E6C27A]" />
                <span className="truncate">Settings</span>
              </span>
            </NavLink>
          </div>
        </nav>
      </div>

      {/* Bottom Profile Section & Pipeline Footer */}
      <div className="pt-4 border-t border-[#1E224A] space-y-3">
        <button
          type="button"
          onClick={() => {
            if (typeof onOpenProfile === "function") {
              onOpenProfile();
            } else {
              navigate("/profile");
            }
          }}
          className="w-full p-2.5 rounded-xl bg-[#06071A] hover:bg-[#121432] border border-[#1E224A] hover:border-[#E6C27A]/35 flex items-center gap-2.5 text-left transition-colors"
        >
          <div className="w-8 h-8 rounded-lg bg-[#E6C27A]/15 border border-[#E6C27A]/35 text-[#F5D793] font-mono text-xs font-bold flex items-center justify-center shrink-0">
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-semibold text-[#F5D793] truncate">{displayName}</div>
            <div className="text-[10px] text-[#E0E1EE]/60 truncate">{displayEmail}</div>
          </div>
          <ProfileIcon className="w-4 h-4 shrink-0 text-[#E6C27A]/80" />
        </button>

        <div className="text-[11px] text-[#E0E1EE]/50 px-2">
          Live Market & ML Pipeline
        </div>
      </div>
    </aside>
  );
}