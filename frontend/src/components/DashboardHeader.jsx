import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

const PLAYFAIR_STYLE = { fontFamily: '"Playfair Display", Georgia, serif' };

function ChevronIcon({ open }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className={`w-4 h-4 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
    >
      <path d="M5 7.5l5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ProfileIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="w-4 h-4 text-[#E6C27A]">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c0-3.5 3.6-6 8-6s8 2.5 8 6" strokeLinecap="round" />
    </svg>
  );
}

function SettingsIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="w-4 h-4 text-[#E6C27A]">
      <circle cx="12" cy="12" r="3" />
      <path
        d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function DashboardHeader({
  user,
  onLogout,
  onSelectProfile,
  onSelectSettings,
}) {
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handleOutsideClick = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    };
    const handleEscape = (e) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, []);

  const emailText = user?.email || "analyst@raistock.local";
  const nameText = user?.full_name || user?.name || emailText.split("@")[0] || "Analyst";

  const handleProfileAction = () => {
    setMenuOpen(false);
    if (typeof onSelectProfile === "function") {
      onSelectProfile();
    } else {
      navigate("/profile");
    }
  };

  const handleSettingsAction = () => {
    setMenuOpen(false);
    if (typeof onSelectSettings === "function") {
      onSelectSettings();
    } else {
      navigate("/settings");
    }
  };

  return (
    <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E6C27A]/15 pb-4">
      <div className="flex items-center gap-3">
        <img
          src="/logo.jpg"
          alt="R-AIstock"
          className="w-10 h-10 rounded-xl object-cover border border-[#E6C27A]/40 shadow-md"
        />
        <div>
          <span
            style={PLAYFAIR_STYLE}
            className="font-semibold tracking-tight text-[#F5D793] text-lg block leading-tight"
          >
            R-AIstock
          </span>
          <span className="text-[11px] text-slate-400">Multi-Agent Equity Research</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0E1029] hover:bg-white/5 border border-[#E6C27A]/20 text-xs sm:text-sm text-slate-200 transition"
          >
            <span>{emailText}</span>
            <ChevronIcon open={menuOpen} />
          </button>

          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 mt-2 w-60 rounded-xl bg-[#0E1029] border border-[#E6C27A]/30 shadow-2xl py-1.5 z-30"
            >
              <div className="px-3.5 py-2 border-b border-white/10">
                <div style={PLAYFAIR_STYLE} className="text-xs font-semibold text-[#F5D793] truncate">
                  {nameText}
                </div>
                <div className="text-[11px] text-slate-400 truncate">{emailText}</div>
              </div>

              <button
                type="button"
                role="menuitem"
                onClick={handleProfileAction}
                className="w-full px-3.5 py-2.5 text-left text-xs text-slate-200 hover:bg-white/5 flex items-center gap-2.5 transition"
              >
                <ProfileIcon />
                <span>Profile</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={handleSettingsAction}
                className="w-full px-3.5 py-2.5 text-left text-xs text-slate-200 hover:bg-white/5 flex items-center gap-2.5 transition"
              >
                <SettingsIcon />
                <span>Settings</span>
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={onLogout}
          className="px-3.5 py-1.5 rounded-lg bg-[#0E1029] hover:bg-white/10 border border-[#E6C27A]/20 text-xs sm:text-sm text-slate-200 transition"
        >
          Sign Out
        </button>
      </div>
    </header>
  );
}