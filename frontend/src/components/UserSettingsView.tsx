import React, { useEffect, useState } from "react";
import { IconCheck, IconSettings, IconShield } from "./Icons";
import { preferencesApi } from "../api";
import type { Market, User, UserPreferences } from "../types";

interface UserSettingsViewProps {
  user: User;
  preferences: UserPreferences | null;
  onUpdatePreferences: (updated: UserPreferences) => void;
}

export function UserSettingsView({ user, preferences, onUpdatePreferences }: UserSettingsViewProps) {
  const [market, setMarket] = useState<Market>(preferences?.market || "NASDAQ");
  const [analysisPeriod, setAnalysisPeriod] = useState<string>(preferences?.analysis_period || "6 months");
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (preferences) {
      setMarket(preferences.market || "NASDAQ");
      setAnalysisPeriod(preferences.analysis_period || "6 months");
    }
  }, [preferences]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveSuccess(false);
    setErrorMsg("");

    try {
      const updated = await preferencesApi.update({
        market,
        analysis_period: analysisPeriod,
      });
      onUpdatePreferences(updated);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to update preferences.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="user-settings-container">
      <div className="settings-header">
        <h2 className="settings-title">Account &amp; Platform Configuration</h2>
        <p className="settings-desc">
          Manage your default exchange market and historical analysis horizon.
        </p>
      </div>

      <div className="settings-grid">
        {/* Profile Details Card */}
        <div className="settings-card profile-card">
          <div className="card-heading">
            <IconShield size={20} className="card-icon" />
            <h3 className="card-title">Investor Profile</h3>
          </div>

          <div className="profile-details-list">
            <div className="detail-item">
              <span className="detail-label">Full Name</span>
              <span className="detail-val">{user.full_name}</span>
            </div>
            <div className="detail-item">
              <span className="detail-label">Email Address</span>
              <span className="detail-val">{user.email}</span>
            </div>
            <div className="detail-item">
              <span className="detail-label">Account Status</span>
              <span className="detail-val active-status">
                <IconCheck size={14} /> Verified Member
              </span>
            </div>
            <div className="detail-item">
              <span className="detail-label">Member Since</span>
              <span className="detail-val">
                {new Date(user.created_at).toLocaleDateString(undefined, {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
              </span>
            </div>
          </div>
        </div>

        {/* Analytical Engine Preferences Form */}
        <div className="settings-card form-card">
          <div className="card-heading">
            <IconSettings size={20} className="card-icon" />
            <h3 className="card-title">Analysis Preferences</h3>
          </div>

          {errorMsg && <div className="settings-alert alert-error">{errorMsg}</div>}
          {saveSuccess && (
            <div className="settings-alert alert-success">
              <IconCheck size={16} /> Preferences successfully updated!
            </div>
          )}

          <form onSubmit={handleSave} className="preferences-form">
            <div className="form-group">
              <label htmlFor="defaultMarket">Default Financial Market</label>
              <select
                id="defaultMarket"
                value={market}
                onChange={(e) => setMarket(e.target.value as Market)}
              >
                <option value="NASDAQ">NASDAQ (US Tech &amp; Growth)</option>
                <option value="NYSE">NYSE (New York Stock Exchange)</option>
                <option value="NSE">NSE (National Stock Exchange of India)</option>
                <option value="BSE">BSE (Bombay Stock Exchange)</option>
              </select>
              <span className="form-hint">Preferred exchange applied to your research workspace.</span>
            </div>

            <div className="form-group">
              <label htmlFor="analysisPeriod">Default Historical Horizon</label>
              <select
                id="analysisPeriod"
                value={analysisPeriod}
                onChange={(e) => setAnalysisPeriod(e.target.value)}
              >
                <option value="1 month">1 Month (Short-term momentum)</option>
                <option value="3 months">3 Months (Quarterly cycle)</option>
                <option value="6 months">6 Months (Semi-annual trend)</option>
                <option value="1 year">1 Year (Annual trend &amp; SMA 200)</option>
                <option value="5 years">5 Years (Multi-cycle structural)</option>
              </select>
              <span className="form-hint">Time window analyzed by technical &amp; multi-agent workflows.</span>
            </div>

            <button type="submit" className="btn-save-preferences" disabled={saving}>
              {saving ? "Updating System Settings…" : "Save Preferences"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
