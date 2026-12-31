import React, { useState } from 'react';
import type { AnalysisPeriod, MarketCode, ThemeMode, UserProfile } from '../types/stockpilot.ts';

interface PreferencesViewProps {
  profile: UserProfile;
  onSave: (updates: {
    fullName: string;
    preferredMarket: MarketCode;
    defaultPeriod: AnalysisPeriod;
    theme: ThemeMode;
  }) => Promise<void>;
}

export const PreferencesView: React.FC<PreferencesViewProps> = ({ profile, onSave }) => {
  const [fullName, setFullName] = useState(profile.fullName);
  const [preferredMarket, setPreferredMarket] = useState<MarketCode>(profile.preferredMarket);
  const [defaultPeriod, setDefaultPeriod] = useState<AnalysisPeriod>(profile.defaultPeriod);
  const [theme, setTheme] = useState<ThemeMode>(profile.theme);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      await onSave({ fullName, preferredMarket, defaultPeriod, theme });
      setSavedMsg('Workspace preferences saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save preferences.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="max-w-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
      <div>
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Workspace Preferences
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Set your default exchange, historical price window, and interface theme. Preferences act
          as defaults and can be overridden per research task.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
            Full Name
          </label>
          <input
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
            Account Email
          </label>
          <input
            type="email"
            disabled
            value={profile.email}
            className="w-full h-10 px-3 text-sm bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-500"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Preferred Market
            </label>
            <select
              value={preferredMarket}
              onChange={(e) => setPreferredMarket(e.target.value as MarketCode)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            >
              <option value="NSE">NSE (India)</option>
              <option value="BSE">BSE (India)</option>
              <option value="NASDAQ">NASDAQ (US)</option>
              <option value="NYSE">NYSE (US)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Default Price Window
            </label>
            <select
              value={defaultPeriod}
              onChange={(e) => setDefaultPeriod(e.target.value as AnalysisPeriod)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            >
              <option value="1M">1 Month</option>
              <option value="3M">3 Months</option>
              <option value="6M">6 Months</option>
              <option value="1Y">1 Year</option>
              <option value="5Y">5 Years</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Appearance
            </label>
            <select
              value={theme}
              onChange={(e) => setTheme(e.target.value as ThemeMode)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            >
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </div>
        </div>

        {savedMsg && (
          <div className="p-3 text-xs text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 rounded-lg">
            {savedMsg}
          </div>
        )}
        {error && (
          <div className="p-3 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 rounded-lg">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="px-5 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors"
        >
          {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </form>
    </section>
  );
};
