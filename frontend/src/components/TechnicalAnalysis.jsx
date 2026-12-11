import React from 'react';
import {
  ResponsiveContainer, ComposedChart, LineChart, Line, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ReferenceLine,
} from 'recharts';
import {
  TrendingUp, Activity, Gauge, BarChart3, ShieldAlert,
  Sparkles, RefreshCw, Info, Compass, Layers,
} from 'lucide-react';

const el = React.createElement;

const LINE_PALETTE = ['#2167E8', '#16845B', '#D97706', '#7C3AED', '#DC4C55', '#0891B2', '#DB2777', '#4F46E5'];

const colors = {
  panel: '#FFFFFF', subPanel: '#F7F9FC', border: '#E3EAF3',
  text: '#17345D', muted: '#61748F', subtle: '#91A1B7',
  primary: '#2167E8', primarySoft: '#EAF2FF',
  green: '#16845B', greenSoft: '#DCFCE7', greenBorder: '#86EFAC',
  amber: '#B45309', amberSoft: '#FEF3C7', amberBorder: '#FCD34D',
  red: '#B91C1C', redSoft: '#FEE2E2', redBorder: '#FCA5A5',
};

const cardStyle = {
  background: colors.panel, border: '1px solid #E3EAF3',
  borderRadius: '16px', padding: '22px',
  boxShadow: '0 4px 18px rgba(35,75,130,0.035)',
};

const sectionTitleStyle = {
  display: 'flex', alignItems: 'center', gap: '9px',
  fontSize: '14px', fontWeight: 800, color: colors.text,
  margin: '0 0 14px', letterSpacing: '0.2px',
};

function getBadgeTone(label) {
  const s = String(label || '').toLowerCase();
  if (s.includes('upward') || s.includes('bullish') || s.includes('golden') || s.includes('low volatility')) {
    return { bg: colors.greenSoft, color: '#15803D', border: colors.greenBorder };
  }
  if (s.includes('downward') || s.includes('bearish') || s.includes('death') || s.includes('overbought') || s.includes('high volatility')) {
    return { bg: colors.redSoft, color: colors.red, border: colors.redBorder };
  }
  return { bg: colors.amberSoft, color: colors.amber, border: colors.amberBorder };
}

function formatLabel(key) {
  return key.split('_').filter((p, i) => !(i === 0 && Number(p) > 0)).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}
export default function TechnicalAnalysis({
  data, loading, error, onSearch,
  watchlists = [], selectedWatchlistOverlayId,
  overlayData, overlayLoading, overlayError, onSelectWatchlistOverlay,
}) {
  const watchlistSelectorCard = el('section', { style: { ...cardStyle, background: 'linear-gradient(180deg, #F7FAFF 0%, #FFFFFF 100%)', borderColor: '#CFE0FA' } },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: overlayData || overlayLoading || overlayError ? '16px' : '0' } },
      el('div', null,
        el('div', { style: { display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', fontWeight: 800, color: colors.text } },
          el(Layers, { size: 17, color: colors.primary }),
          'WATCHLIST MULTI-STOCK OVERLAY & ML TRAJECTORY (1W–1M)'
        ),
        el('p', { style: { margin: '4px 0 0', fontSize: '12px', color: colors.muted } },
          'Select any watchlist below to overlay all its stocks on one normalized chart with ML-predicted 1-week to 1-month trajectories.'
        )
      ),
      el('div', { style: { display: 'flex', gap: '8px', flexWrap: 'wrap' } },
        (watchlists || []).length > 0
          ? watchlists.map(wl => {
              const isSelected = Number(selectedWatchlistOverlayId) === Number(wl.watchlist_id);
              return el('button', {
                key: wl.watchlist_id, type: 'button',
                onClick: () => onSelectWatchlistOverlay && onSelectWatchlistOverlay(wl),
                style: {
                  padding: '8px 14px', borderRadius: '10px', cursor: 'pointer', fontSize: '12px', fontWeight: 800,
                  border: isSelected ? '1.5px solid #2167E8' : '1px solid #CFE0FA',
                  background: isSelected ? colors.primary : colors.panel,
                  color: isSelected ? '#FFFFFF' : colors.primary,
                }
              }, wl.name);
            })
          : el('span', { style: { fontSize: '12px', color: colors.subtle } }, 'No watchlists created yet.')
      )
    ),
    overlayLoading ? el('div', { style: { padding: '24px', textAlign: 'center', fontSize: '13px', fontWeight: 700, color: colors.primary } },
      'Building multi-stock normalized overlay & ML trajectories for watchlist...'
    ) : null,
    overlayError ? el('div', { style: { padding: '12px 14px', borderRadius: '10px', background: colors.redSoft, color: colors.red, fontSize: '12.5px', fontWeight: 700 } },
      overlayError
    ) : null,
    overlayData && !overlayLoading ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: '16px' } },
      el('div', { style: { width: '100%', height: 310 } },
        el(ResponsiveContainer, null,
          el(LineChart, { data: overlayData.chart_series || [] },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10.5, fill: colors.muted }, minTickGap: 24 }),
            el(YAxis, { domain: Array('auto', 'auto'), tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Legend, { wrapperStyle: { fontSize: '11.5px' } }),
            ...(overlayData.tickers || []).flatMap((tk, idx) => {
              const col = LINE_PALETTE[idx % LINE_PALETTE.length];
              return Array(
                el(Line, { key: tk + '_hist', type: 'monotone', dataKey: tk, name: tk + ' (Indexed)', stroke: col, strokeWidth: 2.3, dot: false }),
                el(Line, { key: tk + '_pred', type: 'monotone', dataKey: tk + '_pred', name: tk + ' (1W–1M ML Forecast)', stroke: col, strokeWidth: 2.3, strokeDasharray: '6 4', dot: false })
              );
            })
          )
        )
      ),
      el('div', { style: { overflowX: 'auto', border: '1px solid #E3EAF3', borderRadius: '10px' } },
        el('table', { style: { width: '100%', borderCollapse: 'collapse', fontSize: '12.5px', minWidth: '580px' } },
          el('thead', null,
            el('tr', { style: { background: colors.subPanel, color: colors.muted, fontSize: '11px', textAlign: 'left' } },
              Array('STOCK', 'LATEST CLOSE', 'ML TREND REGIME', 'CONFIDENCE', 'RSI (14)', '1W ML TARGET', '1M ML TARGET').map(h =>
                el('th', { key: h, style: { padding: '10px 12px' } }, h)
              )
            )
          ),
          el('tbody', null,
            (overlayData.stocks_summary || []).map((st, idx) => {
              const col = LINE_PALETTE[idx % LINE_PALETTE.length];
              const tone = getBadgeTone(st.trend_regime);
              return el('tr', { key: st.ticker, style: { borderTop: '1px solid #E3EAF3' } },
                el('td', { style: { padding: '10px 12px', fontWeight: 900, color: col } }, st.ticker),
                el('td', { style: { padding: '10px 12px', fontWeight: 700, color: colors.text } }, st.currency + st.latest_close),
                el('td', { style: { padding: '10px 12px' } }, el('span', { style: { padding: '3px 8px', borderRadius: '6px', background: tone.bg, color: tone.color, fontSize: '11px', fontWeight: 800 } }, st.trend_regime)),
                el('td', { style: { padding: '10px 12px', fontWeight: 700, color: colors.text } }, st.confidence_pct + '%'),
                el('td', { style: { padding: '10px 12px', color: colors.text } }, st.rsi_14),
                el('td', { style: { padding: '10px 12px', fontWeight: 700, color: colors.text } }, st.currency + st.predicted_1w),
                el('td', { style: { padding: '10px 12px', fontWeight: 800, color: st.projected_1m_pct >= 0 ? colors.green : colors.red } }, st.currency + st.predicted_1m + ' (' + (st.projected_1m_pct > 0 ? '+' : '') + st.projected_1m_pct + '%)')
              );
            })
          )
        )
      )
    ) : null
  );
  if (loading) {
    return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '20px' } },
      watchlistSelectorCard,
      el('div', { style: { ...cardStyle, textAlign: 'center', padding: '56px 24px' } },
        el('div', { style: { fontSize: '15px', fontWeight: 800, color: colors.text } }, 'Running Technical Analysis Agent...'),
        el('p', { style: { color: colors.muted, fontSize: '13px', marginTop: '8px' } }, 'Computing SMA, EMA, RSI, MACD, Bollinger Bands, and ML 1W–1M trajectory.')
      )
    );
  }
  if (error) {
    return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '20px' } },
      watchlistSelectorCard,
      el('div', { style: { ...cardStyle, background: colors.redSoft, borderColor: colors.redBorder, color: colors.red } },
        el('strong', null, 'Technical Analysis Error: '), error
      )
    );
  }
  if (!data) {
    return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '20px' } },
      watchlistSelectorCard,
      el('div', { style: { ...cardStyle, textAlign: 'center', padding: '52px 24px' } },
        el(Compass, { size: 28, color: colors.primary, style: { marginBottom: '12px' } }),
        el('h3', { style: { margin: '0 0 8px', color: colors.text, fontSize: '16px' } }, 'No Single Stock Selected Yet'),
        el('p', { style: { margin: 0, color: colors.muted, fontSize: '13px' } }, 'Click any watchlist above to overlay all watchlist stocks, or search a stock in Market Search first.')
      )
    );
  }

  const ml = data.ml_trend_assessment || {};
  const price = data.price_summary || {};
  const ind = data.indicators || {};
  const conditions = data.technical_conditions || [];
  const series = data.chart_series || [];
  const cur = data.currency || '₹';
  const classProbs = Object.entries(ml.class_probabilities || {});
  const maCrossover = ind.sma_50 > ind.sma_200 ? 'Golden Cross (SMA 50 > 200)' : 'Death Cross (SMA 50 < 200)';

  const headerSection = el('section', { style: { ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' } },
    el('div', null,
      el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '1.4px', color: colors.primary, textTransform: 'uppercase', marginBottom: '6px' } }, 'MODULE 4 • SINGLE-STOCK TECHNICAL & ML FORECAST'),
      el('h2', { style: { margin: 0, fontSize: '22px', fontWeight: 900, color: colors.text } },
        data.company_name || data.ticker, ' ',
        el('span', { style: { color: colors.primary, fontSize: '16px' } }, '(' + data.ticker + ')')
      ),
      el('p', { style: { margin: '6px 0 0', fontSize: '12px', color: colors.muted } },
        data.market + ' · Latest Close: ' + cur + price.latest_close + ' (' + (price.daily_change_pct > 0 ? '+' : '') + price.daily_change_pct + '%) · 1M ML Target: ' + cur + (price.predicted_1m_price || '—')
      )
    ),
    onSearch ? el('button', { type: 'button', onClick: () => onSearch(), style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '9px 14px', borderRadius: '10px', border: '1px solid #E3EAF3', background: colors.panel, color: colors.primary, fontSize: '12px', fontWeight: 700, cursor: 'pointer' } },
      el(RefreshCw, { size: 13 }), ' Refresh Live'
    ) : null
  );

  const highlightsStrip = el('section', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '12px' } },
    Array(
      { title: 'ML TREND REGIME', value: ml.trend_regime, sub: ml.confidence_pct + '% RF Confidence' },
      { title: '1W / 1M ML TARGET', value: cur + (price.predicted_1w_price || '—') + ' → ' + cur + (price.predicted_1m_price || '—'), sub: 'Random Forest Trajectory', forceTone: String(ml.trend_regime || '').toLowerCase().includes('upward') ? 'bullish' : String(ml.trend_regime || '').toLowerCase().includes('downward') ? 'bearish' : 'neutral' },
      { title: 'TECHNICAL STRENGTH', value: ml.technical_strength_score + ' / 100', sub: 'Composite Momentum Score', forceTone: ml.technical_strength_score >= 65 ? 'bullish' : ml.technical_strength_score >= 40 ? 'neutral' : 'bearish' },
      { title: 'MOMENTUM REGIME', value: ind.momentum_regime, sub: '14-Day RSI: ' + ind.rsi_14 },
      { title: 'VOLATILITY REGIME', value: ind.volatility_regime, sub: 'Annualized Vol: ' + ind.annualized_volatility_pct + '%' }
    ).map(item => {
      const tone = getBadgeTone(item.forceTone || item.value);
      return el('div', { key: item.title, style: { background: tone.bg, border: '1.5px solid ' + tone.border, borderRadius: '14px', padding: '14px 16px' } },
        el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '0.8px', color: tone.color, opacity: 0.85, marginBottom: '6px' } }, item.title),
        el('div', { style: { fontSize: '14px', fontWeight: 900, color: tone.color, lineHeight: 1.3 } }, item.value || 'N/A'),
        el('div', { style: { fontSize: '11px', fontWeight: 600, color: tone.color, opacity: 0.85, marginTop: '5px' } }, item.sub)
      );
    })
  );

  const priceChartCard = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(TrendingUp, { size: 17, color: colors.primary }), ' HISTORICAL PRICE, INDICATORS & ML 1-WEEK TO 1-MONTH PREDICTED TRAJECTORY'),
    el('div', { style: { width: '100%', height: 310 } },
      el(ResponsiveContainer, null,
        el(ComposedChart, { data: series },
          el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
          el(XAxis, { dataKey: 'date', tick: { fontSize: 10.5, fill: colors.muted }, minTickGap: 24 }),
          el(YAxis, { domain: Array('auto', 'auto'), tick: { fontSize: 11, fill: colors.muted } }),
          el(Tooltip, null),
          el(Legend, { wrapperStyle: { fontSize: '12px' } }),
          el(Line, { type: 'monotone', dataKey: 'close', name: 'Historical Close', stroke: '#17345D', strokeWidth: 2.3, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'sma20', name: 'SMA 20', stroke: '#2167E8', strokeWidth: 1.7, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'sma50', name: 'SMA 50', stroke: '#16845B', strokeWidth: 1.7, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'ema12', name: 'EMA 12', stroke: '#7C3AED', strokeWidth: 1.6, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'ema26', name: 'EMA 26', stroke: '#0891B2', strokeWidth: 1.6, dot: false }),

          el(Line, { type: 'monotone', dataKey: 'bbUpper', name: 'BB Upper', stroke: '#94A3B8', strokeDasharray: '4 4', strokeWidth: 1.1, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'bbLower', name: 'BB Lower', stroke: '#94A3B8', strokeDasharray: '4 4', strokeWidth: 1.1, dot: false }),
          el(Line, { type: 'monotone', dataKey: 'predictedPrice', name: 'ML Predicted Trajectory (1W–1M)', stroke: '#DC2626', strokeWidth: 2.6, strokeDasharray: '6 4', dot: false }),
          el(Line, { type: 'monotone', dataKey: 'upperCone', name: 'Upper Cone (+1σ)', stroke: '#F59E0B', strokeWidth: 1.3, strokeDasharray: '3 3', dot: false }),
          el(Line, { type: 'monotone', dataKey: 'lowerCone', name: 'Lower Cone (-1σ)', stroke: '#F59E0B', strokeWidth: 1.3, strokeDasharray: '3 3', dot: false })
        )
      )
    )
  );
  const oscillatorsRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '18px' } },
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(Gauge, { size: 17, color: colors.primary }), ' RELATIVE STRENGTH INDEX — RSI (14)'),
      el('div', { style: { width: '100%', height: 230 } },
        el(ResponsiveContainer, null,
          el(LineChart, { data: series },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 25 }),
            el(YAxis, { domain: Array(0, 100), tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(ReferenceLine, { y: 70, stroke: '#DC4C55', strokeDasharray: '4 4' }),
            el(ReferenceLine, { y: 30, stroke: '#16845B', strokeDasharray: '4 4' }),
            el(Line, { type: 'monotone', dataKey: 'rsi14', name: 'RSI (14)', stroke: '#7C3AED', strokeWidth: 2, dot: false })
          )
        )
      )
    ),
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(BarChart3, { size: 17, color: colors.primary }), ' MACD (12, 26, 9) & HISTOGRAM'),
      el('div', { style: { width: '100%', height: 230 } },
        el(ResponsiveContainer, null,
          el(ComposedChart, { data: series },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 25 }),
            el(YAxis, { tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Legend, { wrapperStyle: { fontSize: '12px' } }),
            el(Bar, { dataKey: 'histogram', name: 'Histogram', fill: '#93C5FD' }),
            el(Line, { type: 'monotone', dataKey: 'macd', name: 'MACD Line', stroke: '#2167E8', strokeWidth: 2, dot: false }),
            el(Line, { type: 'monotone', dataKey: 'signal', name: 'Signal Line', stroke: '#D97706', strokeWidth: 1.8, dot: false })
          )
        )
      )
    )
  );

  const indicatorsAndLevelsRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '18px' } },
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(Activity, { size: 17, color: colors.primary }), ' TECHNICAL INDICATORS & ML PROBABILITIES'),
      el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px', marginBottom: '16px' } },
        Array(
          ['SMA 20 / SMA 50', cur + ind.sma_20 + ' / ' + cur + ind.sma_50],
          ['SMA 200 (Long-Term)', cur + ind.sma_200],
          ['EMA 12 / EMA 26', cur + ind.ema_12 + ' / ' + cur + ind.ema_26],
          ['RSI (14)', ind.rsi_14],
          ['MACD / Signal', ind.macd_line + ' / ' + ind.macd_signal],
          ['20D Volatility / ATR', ind.annualized_volatility_pct + '% / ' + cur + ind.atr_14]
        ).map(([lbl, v]) =>
          el('div', { key: lbl, style: { padding: '9px 11px', background: colors.subPanel, borderRadius: '9px', border: '1px solid #E3EAF3' } },
            el('div', { style: { fontSize: '10px', color: colors.muted, fontWeight: 700, textTransform: 'uppercase' } }, lbl),
            el('div', { style: { fontSize: '14px', fontWeight: 800, color: colors.text, marginTop: '3px' } }, v)
          )
        )
      ),
      classProbs.map(([clsName, prob]) => {
        const isWinner = clsName === ml.trend_regime;
        return el('div', { key: clsName, style: { marginBottom: '8px' } },
          el('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: '12px', marginBottom: '3px' } },
            el('span', { style: { fontWeight: isWinner ? 800 : 500, color: isWinner ? colors.text : colors.muted } }, clsName),
            el('span', { style: { fontWeight: 700, color: isWinner ? colors.primary : colors.muted } }, prob + '%')
          ),
          el('div', { style: { height: '7px', background: '#E6EEF8', borderRadius: '99px', overflow: 'hidden' } },
            el('div', { style: { width: Math.min(100, Math.max(0, prob)) + '%', height: '100%', background: isWinner ? colors.primary : '#94A3B8', borderRadius: '99px' } })
          )
        );
      })
    ),
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(ShieldAlert, { size: 17, color: colors.primary }), ' KEY PRICE LEVELS, FORECAST & SIGNALS'),
      el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '9px', marginBottom: '14px' } },
        Array(
          ['1W / 1M ML Forecast', cur + (price.predicted_1w_price || '—') + ' / ' + cur + (price.predicted_1m_price || '—')],
          ['MA Structure', maCrossover],
          ['20-Day Support / Res.', cur + price.support_20d + ' / ' + cur + price.resistance_20d],
          ['52-Week High / Low', cur + price.high_52w + ' / ' + cur + price.low_52w]
        ).map(([lbl, v]) =>
          el('div', { key: lbl, style: { padding: '9px 11px', background: colors.subPanel, borderRadius: '8px' } },
            el('div', { style: { fontSize: '10px', color: colors.muted, fontWeight: 700, textTransform: 'uppercase' } }, lbl),
            el('div', { style: { fontSize: '13px', fontWeight: 800, color: colors.text, marginTop: '3px' } }, v)
          )
        )
      ),
      el('div', { style: { display: 'flex', flexDirection: 'column', gap: '8px' } },
        conditions.map((c, idx) => {
          const tone = getBadgeTone(c.type);
          return el('div', { key: idx, style: { padding: '9px 12px', borderRadius: '9px', background: tone.bg, border: '1px solid ' + tone.border } },
            el('div', { style: { fontSize: '12px', fontWeight: 800, color: tone.color } }, c.signal),
            el('div', { style: { fontSize: '11.5px', color: colors.text, marginTop: '2px' } }, c.detail)
          );
        })
      )
    )
  );

  const explanationsSection = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(Sparkles, { size: 17, color: colors.primary }), ' TECHNICAL INDICATOR BREAKDOWN & INTERPRETATION'),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' } },
      Object.entries(data.detailed_explanations || {}).map(([key, text]) =>
        el('div', { key: key, style: { padding: '13px 15px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '10px' } },
          el('div', { style: { fontSize: '11px', fontWeight: 800, color: colors.primary, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '5px' } }, formatLabel(key)),
          el('div', { style: { fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, text)
        )
      )
    )
  );

  const disclaimerBox = el('div', { style: { display: 'flex', alignItems: 'center', gap: '10px', padding: '14px 18px', borderRadius: '12px', background: '#FEF3C7', border: '1px solid #FCD34D', color: '#92400E', fontSize: '12.5px', fontWeight: 600 } },
    el(Info, { size: 17 }),
    data.disclaimer
  );

  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '22px' } },
    watchlistSelectorCard,
    headerSection,
    highlightsStrip,
    priceChartCard,
    oscillatorsRow,
    indicatorsAndLevelsRow,
    explanationsSection,
    disclaimerBox
  );
}
