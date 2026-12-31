import React, { useState } from 'react';
import { Download, Play, Trash2, Upload } from 'lucide-react';
import { authFetch } from '../lib/apiClient.ts';
import type {
  AnalysisPeriod,
  DataSourceMode,
  ImportedDatasetRecord,
  Instrument,
  MarketCode,
  OhlcvBar,
  OhlcvValidationSummary,
} from '../types/stockpilot.ts';
import { parseOhlcvSpreadsheetFile } from '../utils/datasetParser.ts';

interface ImportDataViewProps {
  datasets: ImportedDatasetRecord[];
  defaultPeriod: AnalysisPeriod;
  onSaveDataset: (
    dataset: Omit<ImportedDatasetRecord, 'id' | 'userId' | 'createdAt'>,
  ) => Promise<ImportedDatasetRecord>;
  onDeleteDataset: (id: string) => Promise<void>;
  onLaunchResearch: (params: {
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
    dataset: ImportedDatasetRecord;
  }) => void;
}

function downloadSampleCsv() {
  const rows = ['Date,Open,High,Low,Close,Adj Close,Volume'];
  let price = 1420;
  const start = new Date('2026-06-01T00:00:00Z');
  for (let i = 0; i < 90; i += 1) {
    const d = new Date(start.getTime() + i * 86400_000);
    if (d.getUTCDay() === 0 || d.getUTCDay() === 6) continue;
    const open = price;
    const delta = ((i % 7) - 2.8) * 4.2;
    const close = Math.max(100, open + delta);
    const high = Math.max(open, close) + 8.5;
    const low = Math.min(open, close) - 7.5;
    const vol = 1250000 + (i % 5) * 180000;
    rows.push(
      `${d.toISOString().slice(0, 10)},${open.toFixed(2)},${high.toFixed(2)},${low.toFixed(2)},${close.toFixed(2)},${close.toFixed(2)},${vol}`,
    );
    price = close;
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'stockpilot_sample_ohlcv.csv';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export const ImportDataView: React.FC<ImportDataViewProps> = ({
  datasets,
  defaultPeriod,
  onSaveDataset,
  onDeleteDataset,
  onLaunchResearch,
}) => {
  const [ticker, setTicker] = useState('CUSTOM');
  const [companyName, setCompanyName] = useState('User Imported Equity');
  const [exchange, setExchange] = useState<MarketCode>('NSE');
  const [currency, setCurrency] = useState('INR');
  const [fileName, setFileName] = useState('');
  const [validated, setValidated] = useState<{
    bars: OhlcvBar[];
    summary: OhlcvValidationSummary;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setValidated(null);
    setBusy(true);
    setFileName(file.name);
    try {
      const rawRows = await parseOhlcvSpreadsheetFile(file);
      const resp = await authFetch('/api/v1/datasets/validate', {
        method: 'POST',
        body: JSON.stringify({ rows: rawRows }),
      });
      const data = (await resp.json()) as {
        bars?: OhlcvBar[];
        summary?: OhlcvValidationSummary;
        error?: string;
      };
      if (!resp.ok || !data.bars || !data.summary) {
        throw new Error(data.error || 'Validation failed.');
      }
      setValidated({ bars: data.bars, summary: data.summary });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to parse uploaded file.');
    } finally {
      setBusy(false);
    }
  };

  const handleSave = async () => {
    if (!validated || !validated.summary.isValid) return;
    setBusy(true);
    setError(null);
    try {
      await onSaveDataset({
        fileName: fileName || 'uploaded.csv',
        ticker: ticker.trim().toUpperCase(),
        companyName: companyName.trim(),
        exchange,
        currency: currency.trim().toUpperCase(),
        rowCount: validated.bars.length,
        dateFrom: validated.summary.dateFrom,
        dateTo: validated.summary.dateTo,
        validationSummary: validated.summary,
        rows: validated.bars,
      });
      setValidated(null);
      setFileName('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save dataset.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Import CSV / Excel OHLCV Data
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Upload historical Date, Open, High, Low, Close, and Volume spreadsheets. Provenance is
              tracked strictly as user_imported.
            </p>
          </div>
          <button
            type="button"
            onClick={downloadSampleCsv}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-lg whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download Sample CSV</span>
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Ticker Symbol
            </label>
            <input
              type="text"
              value={ticker}
              onChange={(e) => setTicker(e.target.value)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Company Name
            </label>
            <input
              type="text"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Exchange
            </label>
            <select
              value={exchange}
              onChange={(e) => setExchange(e.target.value as MarketCode)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            >
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Currency
            </label>
            <input
              type="text"
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="w-full h-10 px-3 text-sm bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg"
            />
          </div>
        </div>

        <label className="flex flex-col items-center justify-center border border-dashed border-slate-300 dark:border-slate-700 rounded-xl p-6 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors">
          <Upload className="w-5 h-5 text-teal-700 dark:text-teal-400 mb-2" />
          <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
            {busy ? 'Validating dataset...' : fileName || 'Choose .csv or .xlsx file'}
          </span>
          <span className="text-xs text-slate-500 mt-1">
            Required columns: Date, Open, High, Low, Close, Volume (max 2,500 rows)
          </span>
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={handleFileChange}
            className="hidden"
          />
        </label>

        {error && (
          <div className="p-3 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 rounded-lg">
            {error}
          </div>
        )}

        {validated && (
          <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                Validation Result:{' '}
                <span
                  className={
                    validated.summary.isValid
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-rose-600 dark:text-rose-400'
                  }
                >
                  {validated.summary.isValid ? 'Passed' : 'Failed'}
                </span>
              </span>
              <span className="font-mono text-slate-500 tabular-nums">
                Valid Rows: {validated.summary.validRows}/{validated.summary.totalRows} · Range:{' '}
                {validated.summary.dateFrom} to {validated.summary.dateTo}
              </span>
            </div>

            {validated.summary.warnings.map((w, i) => (
              <div key={i} className="text-amber-600 dark:text-amber-400">
                Warning: {w}
              </div>
            ))}
            {validated.summary.errors.map((errMsg, i) => (
              <div key={i} className="text-rose-600 dark:text-rose-400">
                Error: {errMsg}
              </div>
            ))}

            {validated.summary.isValid && (
              <button
                type="button"
                disabled={busy}
                onClick={handleSave}
                className="px-4 py-2 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg"
              >
                Save Dataset to Workspace
              </button>
            )}
          </div>
        )}
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Saved Imported Datasets ({datasets.length})
        </h3>
        {datasets.length === 0 ? (
          <div className="py-6 text-center text-xs text-slate-500">
            No imported datasets saved yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg">
            {datasets.map((ds) => (
              <div
                key={ds.id}
                className="px-4 py-3 flex flex-wrap items-center justify-between gap-4"
              >
                <div>
                  <div className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {ds.companyName} ({ds.fileName})
                  </div>
                  <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                    {ds.exchange}:{ds.ticker} · {ds.rowCount} sessions · {ds.dateFrom} to{' '}
                    {ds.dateTo} · {ds.currency}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      onLaunchResearch({
                        instrument: {
                          ticker: ds.ticker,
                          companyName: ds.companyName,
                          exchange: ds.exchange,
                          providerSymbol: ds.ticker,
                          currency: ds.currency,
                          provider: 'user-csv-import',
                        },
                        period: defaultPeriod,
                        dataSourceMode: 'csv_import',
                        dataset: ds,
                      })
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-md whitespace-nowrap"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>Analyze Dataset</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteDataset(ds.id)}
                    className="p-2 text-slate-400 hover:text-rose-600"
                    aria-label={`Delete dataset ${ds.fileName}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
