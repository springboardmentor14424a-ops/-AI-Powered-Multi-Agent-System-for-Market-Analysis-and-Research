import React from "react";

export const CandlestickIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 3v18h18" />
    <line x1="8" y1="6" x2="8" y2="16" />
    <rect x="6.5" y="8" width="3" height="6" rx="0.5" fill="currentColor" fillOpacity="0.2" />
    <line x1="13" y1="8" x2="13" y2="18" />
    <rect x="11.5" y="10" width="3" height="5" rx="0.5" />
    <line x1="18" y1="4" x2="18" y2="14" />
    <rect x="16.5" y="6" width="3" height="6" rx="0.5" fill="currentColor" fillOpacity="0.2" />
  </svg>
);

export const PortfolioIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="7" width="18" height="13" rx="2" />
    <path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    <circle cx="17" cy="15" r="3.2" fill="#0E1029" />
    <path d="M17 13.8v2.4M16.2 14.4h1.6" />
  </svg>
);

export const HistoryLedgerIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
    <polyline points="14 2 14 8 20 8" />
    <line x1="8" y1="13" x2="16" y2="13" />
    <line x1="8" y1="17" x2="13" y2="17" />
  </svg>
);

export const PreferencesSliderIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <line x1="4" y1="6" x2="20" y2="6" />
    <circle cx="9" cy="6" r="2" fill="#0E1029" />
    <line x1="4" y1="12" x2="20" y2="12" />
    <circle cx="15" cy="12" r="2" fill="#0E1029" />
    <line x1="4" y1="18" x2="20" y2="18" />
    <circle cx="10" cy="18" r="2" fill="#0E1029" />
  </svg>
);

export const ForecastIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 3v18h18" />
    <polyline points="6 14 10 10 14 12 20 6" />
    <polyline points="16 6 20 6 20 10" />
    <polyline points="6 18 11 15 15 17 20 15" strokeDasharray="2 2" />
  </svg>
);

export const RiskAlertIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
    <line x1="12" y1="9" x2="12" y2="13" />
    <line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

export const BullGrowthIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 20h18" />
    <rect x="5" y="13" width="3" height="7" rx="0.5" />
    <rect x="10.5" y="9" width="3" height="11" rx="0.5" />
    <rect x="16" y="5" width="3" height="15" rx="0.5" />
    <path d="M4 10l6-4 4 2 6-5" />
  </svg>
);

export const CompanyBuildingIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <rect x="6" y="3" width="12" height="18" rx="1" />
    <path d="M2 9h4v12H2zM18 9h4v12h-4z" />
    <path d="M10 7h4M10 11h4M10 15h4" />
  </svg>
);

export const EyeInspectIcon = ({ className = "w-4 h-4" }) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
);
export function GoldenClimbingStockIcon({ className = "w-3.5 h-3.5 shrink-0" }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3 17L9.5 10.5L13.5 14.5L21 7"
        stroke="#f5bb5d"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M15.5 7H21V12.5"
        stroke="#f5bb5d"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="9.5" cy="10.5" r="1.4" fill="#f5bb5d" />
      <circle cx="13.5" cy="14.5" r="1.4" fill="#f5bb5d" />
    </svg>
  );
}