import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import Preferences from "../components/Preferences.jsx";
import ResearchHistory from "../components/ResearchHistory.jsx";
import Watchlist from "../components/Watchlist.jsx";
import { Alert, Logo } from "../components/ui.jsx";

const TABS = [
  { id: "history", label: "Research History" },
  { id: "watchlist", label: "Watchlist" },
  { id: "preferences", label: "Preferences" },
];

export default function Dashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState("history");
  const [prefs, setPrefs] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getPreferences().then(setPrefs).catch((e) => setError(e.message));
  }, []);

  // Shared by the history and watchlist tabs. The backend applies the user's saved
  // analysis period; the user id comes from the JWT, never from this request.
  const startResearch = useCallback(async (ticker, market) => {
    await api.startResearch({ ticker, market });
    setRefreshKey((k) => k + 1);
    setTab("history");
  }, []);

  async function onLogout() {
    await logout();
    navigate("/login");
  }

  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
        <Logo />
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 rounded-full border border-ink-600 bg-ink-850/80 py-1 pl-1 pr-4 transition duration-200 hover:border-neon-400/50 hover:shadow-glow-sm">
            <span className="grid h-8 w-8 place-items-center rounded-full bg-neon-400 text-xs font-bold text-ink-950">{initials}</span>
            <span className="text-sm text-ink-100">{user.full_name}</span>
          </div>
          <button className="btn-secondary" onClick={onLogout}>Log out</button>
        </div>
      </header>

      <nav className="mb-6 flex gap-1 overflow-x-auto border-b border-ink-600">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)} className={`tab ${tab === t.id ? "tab-active" : ""}`}>
            {t.label}
          </button>
        ))}
      </nav>

      <div className="mb-4"><Alert>{error}</Alert></div>

      {tab === "history" && <ResearchHistory prefs={prefs} onStartResearch={startResearch} refreshKey={refreshKey} />}
      {tab === "watchlist" && <Watchlist prefs={prefs} onStartResearch={startResearch} />}
      {tab === "preferences" && <Preferences prefs={prefs} onSaved={setPrefs} />}
    </div>
  );
}
