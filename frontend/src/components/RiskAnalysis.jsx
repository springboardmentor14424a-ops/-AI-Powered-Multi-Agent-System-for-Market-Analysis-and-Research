import React from 'react';
import {
  ResponsiveContainer, AreaChart, Area, LineChart, Line,
  XAxis, YAxis, CartesianGrid, Tooltip,Legend
} from 'recharts';
import {
  ShieldAlert, Activity, TrendingDown, AlertTriangle,
  Sparkles, RefreshCw, CheckCircle2, Layers,
} from 'lucide-react';

const el = React.createElement;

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
  if (s.includes('low risk') || s.includes('defensive') || s.includes('consensus') || s.includes('bullish')) {
    return { bg: colors.greenSoft, color: '#15803D', border: colors.greenBorder };
  }
  if (s.includes('high risk') || s.includes('aggressive') || s.includes('conflict') || s.includes('bearish')) {
    return { bg: colors.redSoft, color: colors.red, border: colors.redBorder };
  }
  return { bg: colors.amberSoft, color: colors.amber, border: colors.amberBorder };
}

function formatLabel(key) {
  return key.split('_').filter((p, i) => !(i === 0 && Number(p) > 0)).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}
export default function RiskAnalysis({ data, loading, error, onSearch }) {
  if (loading) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '56px 24px' } },
      el('div', { style: { fontSize: '15px', fontWeight: 800, color: colors.text } }, 'Running Risk & Cross-Agent Reliability Audit...'),
      el('p', { style: { color: colors.muted, fontSize: '13px', marginTop: '8px' } }, 'Calculating volatility, Beta, drawdown, 95% VaR, stress scenarios, and cross-agent conflicts.')
    );
  }
  if (error) {
    return el('div', { style: { ...cardStyle, background: colors.redSoft, borderColor: colors.redBorder, color: colors.red } },
      el('strong', null, 'Risk Analysis Error: '), error
    );
  }
  if (!data) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '52px 24px' } },
      el(ShieldAlert, { size: 28, color: colors.primary, style: { marginBottom: '12px' } }),
      el('h3', { style: { margin: '0 0 8px', color: colors.text, fontSize: '16px' } }, 'No Stock Selected for Risk Analysis'),
      el('p', { style: { margin: 0, color: colors.muted, fontSize: '13px' } }, 'Search for any stock in Market Search first, then open Risk Analysis.')
    );
  }

  const ml = data.ml_risk_assessment || {};
  const m = data.risk_metrics || {};
  const audit = data.cross_agent_audit || {};
  const scenarios = data.scenarios || [];
  const series = data.chart_series || [];
  const scenarioSeries = data.scenario_chart_series || [];
  const cur = data.currency || '₹';
  const classProbs = Object.entries(ml.class_probabilities || {});

  const headerSection = el('section', { style: { ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' } },
    el('div', null,
      el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '1.4px', color: colors.primary, textTransform: 'uppercase', marginBottom: '6px' } }, 'MODULE 6 • RISK ANALYSIS & RELIABILITY AGENT'),
      el('h2', { style: { margin: 0, fontSize: '22px', fontWeight: 900, color: colors.text } },
        data.company_name || data.ticker, ' ',
        el('span', { style: { color: colors.primary, fontSize: '16px' } }, '(' + data.ticker + ')')
      ),
      el('p', { style: { margin: '6px 0 0', fontSize: '12px', color: colors.muted } },
        data.market + ' · ' + data.sector + ' · Benchmark: ' + data.benchmark
      )
    ),
    onSearch ? el('button', { type: 'button', onClick: () => onSearch(), style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '9px 14px', borderRadius: '10px', border: '1px solid #E3EAF3', background: colors.panel, color: colors.primary, fontSize: '12px', fontWeight: 700, cursor: 'pointer' } },
      el(RefreshCw, { size: 13 }), ' Refresh Risk Audit'
    ) : null
  );

  const highlightsStrip = el('section', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '12px' } },
    Array(
      { title: 'ML RISK REGIME', value: ml.risk_regime, sub: ml.confidence_pct + '% RF Confidence' },
      { title: 'COMPOSITE RISK SCORE', value: ml.composite_risk_score + ' / 100', sub: 'Higher = More Volatile', forceTone: ml.composite_risk_score <= 35 ? 'low risk' : ml.composite_risk_score >= 65 ? 'high risk' : 'moderate' },
      { title: 'MARKET BETA (β)', value: m.market_beta + 'x', sub: 'vs. ' + data.benchmark, forceTone: m.market_beta <= 1.0 ? 'low risk' : m.market_beta >= 1.35 ? 'high risk' : 'moderate' },
      { title: 'MAX DRAWDOWN (1Y)', value: m.max_drawdown_pct + '%', sub: 'Current DD: ' + m.current_drawdown_pct + '%', forceTone: m.max_drawdown_pct >= -15 ? 'low risk' : m.max_drawdown_pct <= -28 ? 'high risk' : 'moderate' },
      { title: 'CROSS-AGENT AUDIT', value: audit.reliability_status, sub: (audit.conflicts || []).length + ' Conflict(s) Flagged' }
    ).map(item => {
      const tone = getBadgeTone(item.forceTone || item.value);
      return el('div', { key: item.title, style: { background: tone.bg, border: '1.5px solid ' + tone.border, borderRadius: '14px', padding: '14px 16px' } },
        el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '0.8px', color: tone.color, opacity: 0.85, marginBottom: '6px' } }, item.title),
        el('div', { style: { fontSize: '14px', fontWeight: 900, color: tone.color, lineHeight: 1.3 } }, item.value || 'N/A'),
        el('div', { style: { fontSize: '11px', fontWeight: 600, color: tone.color, opacity: 0.85, marginTop: '5px' } }, item.sub)
      );
    })
  );
  const crossAgentCard = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(Layers, { size: 17, color: colors.primary }), ' CROSS-AGENT RELIABILITY & DISAGREEMENT DETECTOR'),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '12px', marginBottom: '14px' } },
      (audit.agent_stances || []).map((st, idx) => {
        const tone = getBadgeTone(st.stance);
        return el('div', { key: idx, style: { padding: '13px 15px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '11px' } },
          el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' } },
            el('span', { style: { fontSize: '12px', fontWeight: 800, color: colors.text } }, st.agent),
            el('span', { style: { padding: '3px 9px', borderRadius: '6px', background: tone.bg, color: tone.color, fontSize: '11px', fontWeight: 800 } }, st.stance)
          ),
          el('div', { style: { fontSize: '13px', fontWeight: 800, color: colors.primary, marginBottom: '3px' } }, st.verdict),
          el('div', { style: { fontSize: '11.5px', color: colors.muted } }, st.detail)
        );
      })
    ),
    (audit.conflicts || []).length > 0
      ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '10px' } },
          audit.conflicts.map((c, idx) =>
            el('div', { key: idx, style: { display: 'flex', alignItems: 'center', gap: '9px', padding: '11px 14px', borderRadius: '10px', background: colors.redSoft, border: '1px solid #FCA5A5', color: colors.red, fontSize: '12.5px', fontWeight: 700 } },
              el(AlertTriangle, { size: 16 }), c
            )
          )
        )
      : el('div', { style: { display: 'flex', alignItems: 'center', gap: '8px', padding: '10px 14px', borderRadius: '10px', background: colors.greenSoft, border: '1px solid #86EFAC', color: '#15803D', fontSize: '12.5px', fontWeight: 700, marginBottom: '10px' } },
          el(CheckCircle2, { size: 16 }), 'No directional contradictions detected across Fundamental, Technical, and Sentiment agents.'
        ),
    (audit.data_warnings || []).length > 0 ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: '6px' } },
      audit.data_warnings.map((w, idx) =>
        el('div', { key: idx, style: { padding: '8px 12px', borderRadius: '8px', background: colors.amberSoft, color: colors.amber, fontSize: '12px', fontWeight: 600 } }, 'Caveat: ' + w)
      )
    ) : null
  );

  const chartsRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '18px' } },
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(TrendingDown, { size: 17, color: colors.primary }), ' HISTORICAL DRAWDOWN CURVE (PEAK-TO-TROUGH %)'),
      el('div', { style: { width: '100%', height: 230 } },
        el(ResponsiveContainer, null,
          el(AreaChart, { data: series },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 25 }),
            el(YAxis, { unit: '%', tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, { formatter: val => val + '%' }),
            el(Area, { type: 'monotone', dataKey: 'drawdownPct', name: 'Drawdown (%)', stroke: '#DC4C55', fill: '#FEE2E2', strokeWidth: 2 })
          )
        )
      )
    ),
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(Activity, { size: 17, color: colors.primary }), ' ROLLING 20-DAY ANNUALIZED VOLATILITY (%)'),
      el('div', { style: { width: '100%', height: 230 } },
        el(ResponsiveContainer, null,
          el(LineChart, { data: series },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 25 }),
            el(YAxis, { unit: '%', tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, { formatter: val => val + '%' }),
            el(Line, { type: 'monotone', dataKey: 'rollingVolPct', name: '20D Volatility (%)', stroke: '#D97706', strokeWidth: 2, dot: false })
          )
        )
      )
    )
  );
  const metricsAndScenariosRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '18px' } },
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(ShieldAlert, { size: 17, color: colors.primary }), ' QUANTITATIVE RISK METRICS & ML PROBABILITIES'),
      el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px', marginBottom: '16px' } },
        Array(
          ['Annualized Volatility (1Y)', m.annualized_volatility_pct + '%'],
          ['20D / 60D Volatility', m.volatility_20d_pct + '% / ' + m.volatility_60d_pct + '%'],
          ['Daily 95% VaR', m.daily_var_95_pct + '%'],
          ['Daily 95% CVaR (Tail)', m.daily_cvar_95_pct + '%'],
          ['Sharpe Ratio', m.sharpe_ratio],
          ['Sortino Ratio', m.sortino_ratio]
        ).map(([lbl, v]) =>
          el('div', { key: lbl, style: { padding: '9px 11px', background: colors.subPanel, borderRadius: '9px', border: '1px solid #E3EAF3' } },
            el('div', { style: { fontSize: '10px', color: colors.muted, fontWeight: 700, textTransform: 'uppercase' } }, lbl),
            el('div', { style: { fontSize: '14px', fontWeight: 800, color: colors.text, marginTop: '3px' } }, v)
          )
        )
      ),
      classProbs.map(([clsName, prob]) => {
        const isWinner = clsName === ml.risk_regime;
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
      el('h3', { style: sectionTitleStyle }, el(Sparkles, { size: 17, color: colors.primary }), ' ALTERNATIVE SCENARIO STRESS ANALYSIS (90-DAY)'),
      el('div', { style: { display: 'flex', flexDirection: 'column', gap: '10px' } },
        scenarios.map((sc, idx) => {
          const isBull = sc.return_pct >= 0 && idx === 0;
          const isBear = sc.return_pct < 0;
          const badgeBg = isBull ? colors.greenSoft : isBear ? colors.redSoft : colors.amberSoft;
          const badgeCol = isBull ? '#15803D' : isBear ? colors.red : colors.amber;
          
          return el('div', { key: idx, style: { padding: '12px 14px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '10px' } },
            el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' } },
              el('span', { style: { fontSize: '13px', fontWeight: 800, color: colors.text } }, sc.scenario),
              el('span', { style: { padding: '3px 9px', borderRadius: '6px', background: badgeBg, color: badgeCol, fontSize: '12px', fontWeight: 800 } }, cur + sc.projected_price + ' (' + (sc.return_pct > 0 ? '+' : '') + sc.return_pct + '%)')
            ),
            el('div', { style: { fontSize: '11.5px', color: colors.muted } }, sc.assumption)
          );
        })
      ),
      scenarioSeries.length > 0 ? el('div', { style: { width: '100%', height: 220, marginTop: '14px' } },
        el(ResponsiveContainer, null,
          el(LineChart, { data: scenarioSeries },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'date', tick: { fontSize: 10, fill: colors.muted }, minTickGap: 20 }),
            el(YAxis, { domain: Array('auto', 'auto'), tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Legend, { wrapperStyle: { fontSize: '11.5px' } }),
            el(Line, { type: 'monotone', dataKey: 'upturn', name: 'Upturn (Bull)', stroke: '#16845B', strokeWidth: 2.2, dot: false }),
            el(Line, { type: 'monotone', dataKey: 'oscillating', name: 'Oscillating (Sideways)', stroke: '#D97706', strokeWidth: 2, strokeDasharray: '5 4', dot: false }),
            el(Line, { type: 'monotone', dataKey: 'downturn', name: 'Downturn (Bear)', stroke: '#DC4C55', strokeWidth: 2.2, dot: false })
          )
        )
      ) : null
    )
  );
   

  const explanationsSection = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(ShieldAlert, { size: 17, color: colors.primary }), ' RISK ASSESSMENT, UNCERTAINTY & LIMITATIONS'),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' } },
      Object.entries(data.detailed_explanations || {}).map(([key, text]) =>
        el('div', { key: key, style: { padding: '13px 15px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '10px' } },
          el('div', { style: { fontSize: '11px', fontWeight: 800, color: colors.primary, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '5px' } }, formatLabel(key)),
          el('div', { style: { fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, Array.isArray(text) ? text.join(' ') : text)
        )
      )
    )
  );

  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '22px' } },
    headerSection,
    highlightsStrip,
    crossAgentCard,
    chartsRow,
    metricsAndScenariosRow,
    explanationsSection
  );
}
