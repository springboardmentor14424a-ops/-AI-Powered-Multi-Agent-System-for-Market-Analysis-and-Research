import React, { useState } from 'react';
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { AnalysisPeriod, Instrument, TechnicalChartPoint } from '../types/stockpilot.ts';

interface StockChartsProps {
  instrument: Instrument;
  period: AnalysisPeriod;
  series: TechnicalChartPoint[];
}

export const StockCharts: React.FC<StockChartsProps> = ({ instrument, period, series }) => {
  const [activeChart, setActiveChart] = useState<'price' | 'rsi' | 'macd' | 'drawdown'>('price');

  if (!series || series.length === 0) {
    return (
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 text-sm text-slate-500 dark:text-slate-400">
        No chart observations available for {instrument.exchange}:{instrument.ticker}.
      </div>
    );
  }

  const displaySeries = series.length > 260 ? series.slice(-260) : series;

  return (
    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            {instrument.exchange}:{instrument.ticker} Price &amp; Indicator Series
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums mt-0.5">
            Currency: {instrument.currency} · Interval: 1D · Period: {period} · SMA(20,50) ·
            RSI(14) · MACD(12,26,9)
            {series.length > 260 ? ` · Plotting latest 260 of ${series.length} sessions` : ''}
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg">
          {(
            [
              ['price', 'Price & SMA'],
              ['rsi', 'RSI (14)'],
              ['macd', 'MACD'],
              ['drawdown', 'Drawdown'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveChart(key)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                activeChart === key
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="h-80 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {activeChart === 'price' ? (
            <ComposedChart data={displaySeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis
                dataKey="date"
                tick={{ fontSize: 11, fill: '#64748b' }}
                minTickGap={28}
              />
              <YAxis
                domain={['auto', 'auto']}
                tick={{ fontSize: 11, fill: '#64748b' }}
                width={58}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                  borderRadius: '8px',
                }}
              />
              <Area
                type="monotone"
                dataKey="close"
                name={`Close (${instrument.currency})`}
                stroke="#0f766e"
                fill="#0f766e"
                fillOpacity={0.12}
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="sma20"
                name="SMA (20)"
                stroke="#d97706"
                strokeWidth={1.5}
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="sma50"
                name="SMA (50)"
                stroke="#4f46e5"
                strokeWidth={1.5}
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="ema12"
                name="EMA (12)"
                stroke="#0891b2"
                strokeWidth={1.5}
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="ema26"
                name="EMA (26)"
                stroke="#9333ea"
                strokeWidth={1.5}
                dot={false}
                connectNulls={false}
              />
            </ComposedChart>
          ) : activeChart === 'rsi' ? (
            <ComposedChart data={displaySeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={28} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748b' }} width={42} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                  borderRadius: '8px',
                }}
              />
              <ReferenceLine y={70} stroke="#dc2626" strokeDasharray="4 4" />
              <ReferenceLine y={30} stroke="#16a34a" strokeDasharray="4 4" />
              <Line
                type="monotone"
                dataKey="rsi14"
                name="RSI (14)"
                stroke="#0f766e"
                strokeWidth={2}
                dot={false}
              />
            </ComposedChart>
          ) : activeChart === 'macd' ? (
            <ComposedChart data={displaySeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={28} />
              <YAxis tick={{ fontSize: 11, fill: '#64748b' }} width={48} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                  borderRadius: '8px',
                }}
              />
              <ReferenceLine y={0} stroke="#64748b" />
              <Bar dataKey="macdHist" name="Histogram" fill="#94a3b8" opacity={0.5} />
              <Line
                type="monotone"
                dataKey="macd"
                name="MACD (12,26)"
                stroke="#0f766e"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="macdSignal"
                name="Signal (9)"
                stroke="#d97706"
                strokeWidth={1.5}
                dot={false}
              />
            </ComposedChart>
          ) : (
            <ComposedChart data={displaySeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={28} />
              <YAxis
                domain={['auto', 0]}
                tick={{ fontSize: 11, fill: '#64748b' }}
                width={48}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  color: '#f8fafc',
                  fontSize: '12px',
                  borderRadius: '8px',
                }}
              />
              <Area
                type="monotone"
                dataKey="drawdownPct"
                name="Drawdown (%)"
                stroke="#dc2626"
                fill="#dc2626"
                fillOpacity={0.14}
                strokeWidth={1.75}
                dot={false}
              />
            </ComposedChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
};
