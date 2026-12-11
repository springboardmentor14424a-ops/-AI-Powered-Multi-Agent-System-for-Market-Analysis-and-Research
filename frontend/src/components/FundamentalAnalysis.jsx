import React from 'react';
import {
  ResponsiveContainer, ComposedChart, BarChart, Bar, Line,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, Cell,
} from 'recharts';
import {
  TrendingUp, ShieldCheck, Award, BarChart3, History,
  Users, Database, Sparkles, CheckCircle2, AlertTriangle, RefreshCw,
} from 'lucide-react';

const el = React.createElement;

const colors = {
  panel: '#FFFFFF', subPanel: '#F7F9FC', border: '#E3EAF3',
  text: '#17345D', muted: '#61748F', subtle: '#91A1B7',
  primary: '#2167E8', primarySoft: '#EAF2FF',
  green: '#16845B', greenSoft: '#E9F8F1', greenBorder: '#B9E5CC',
  amber: '#D97706', amberSoft: '#FEF3C7',
  red: '#DC4C55', redSoft: '#FFF0F0',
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

function getRangeStyle(range) {
  const r = String(range || '').toLowerCase();
  if (r.includes('highly')) return { bg: colors.greenSoft, color: colors.green, border: colors.greenBorder };
  if (r.includes('moderately')) return { bg: colors.amberSoft, color: colors.amber, border: '#FDE68A' };
  return { bg: colors.redSoft, color: colors.red, border: '#FECACA' };
}

function getStabilityColor(score) {
  if (score >= 70) return colors.green;
  if (score >= 45) return colors.amber;
  return colors.red;
}

function formatLabel(key) {
  return key.split('_').filter((p, i) => !(i === 0 && Number(p) > 0)).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}
export default function FundamentalAnalysis({ data, loading, error, onSearch }) {
  if (loading) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '56px 24px' } },
      el('div', { style: { fontSize: '15px', fontWeight: 800, color: colors.text } }, 'Running Fundamental Analysis Agent...'),
      el('p', { style: { color: colors.muted, fontSize: '13px', marginTop: '8px' } }, 'Fetching live financial statements, benchmarking peers, and running Random Forest inference.')
    );
  }
  if (error) {
    return el('div', { style: { ...cardStyle, background: colors.redSoft, borderColor: '#FECACA', color: '#B91C1C' } },
      el('strong', null, 'Fundamental Analysis Error: '), error
    );
  }
  if (!data) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '52px 24px' } },
      el(Sparkles, { size: 28, color: colors.primary, style: { marginBottom: '12px' } }),
      el('h3', { style: { margin: '0 0 8px', color: colors.text, fontSize: '16px' } }, 'No Stock Selected for Fundamental Analysis'),
      el('p', { style: { margin: 0, color: colors.muted, fontSize: '13px' } }, 'Search for a stock in Market Search first, then open this tab.')
    );
  }

  const rev = data.revenue_and_earnings || {};
  const ml = data.ml_profitability_assessment || {};
  const debt = data.debt_and_stability || {};
  const ratios = data.financial_ratios || {};
  const hist = data.historical_performance || {};
  const peer = data.peer_comparison || {};
  const quality = data.data_quality || {};
  const verdict = data.agent_verdict || {};

  const rangeBadge = getRangeStyle(ml.profitability_range);
  const stabilityColor = getStabilityColor(Number(debt.stability_score || 0));
  const unitLabel = data.market && data.market.includes('Indian') ? '₹ Cr' : '$B';

  const yearlyChartData = [...(hist.yearly_table || [])].reverse().map(row => ({
    year: row.fiscal_date ? row.fiscal_date.slice(0, 4) : 'N/A',
    revenue: row.revenue ? Number((row.revenue / (data.market && data.market.includes('Indian') ? 1e7 : 1e9)).toFixed(2)) : 0,
    netIncome: row.net_income ? Number((row.net_income / (data.market && data.market.includes('Indian') ? 1e7 : 1e9)).toFixed(2)) : 0,
    netMargin: row.net_margin_pct != null ? row.net_margin_pct : 0,
  }));

  const peerChartData = [
    { name: data.ticker, roe: Number(ml.roe_pct || 0), isTarget: true },
    ...(peer.peers_table || []).map(p => ({ name: p.ticker, roe: Number(p.roe_pct || 0), isTarget: false })),
    ...(peer.peer_averages && peer.peer_averages.avg_roe_pct != null ? [{ name: 'Peer Avg', roe: Number(peer.peer_averages.avg_roe_pct), isTarget: false }] : []),
  ];

  const classProbEntries = Object.entries(ml.class_probabilities || {});

  const headerSection = el('section', { style: { ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' } },
    el('div', null,
      el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '1.4px', color: colors.primary, textTransform: 'uppercase', marginBottom: '6px' } }, 'MODULE 3 • FUNDAMENTAL ANALYSIS AGENT'),
      el('h2', { style: { margin: 0, fontSize: '22px', fontWeight: 900, color: colors.text } },
        data.company_name || data.ticker, ' ',
        el('span', { style: { color: colors.primary, fontSize: '16px' } }, '(' + data.ticker + ')')
      ),
      el('p', { style: { margin: '6px 0 0', fontSize: '12px', color: colors.muted } },
        data.market + ' · ' + data.sector + ' · ' + data.industry + (data.fiscal_period ? ' · Latest FY: ' + data.fiscal_period : '')
      )
    ),
    el('div', { style: { display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' } },
      el('span', { style: { padding: '8px 14px', borderRadius: '10px', background: rangeBadge.bg, color: rangeBadge.color, border: '1px solid ' + rangeBadge.border, fontSize: '12px', fontWeight: 800 } },
        ml.profitability_range + ' (' + ml.confidence_pct + '%)'
      ),
      onSearch ? el('button', { type: 'button', onClick: () => onSearch(), style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '9px 14px', borderRadius: '10px', border: '1px solid #E3EAF3', background: colors.panel, color: colors.primary, fontSize: '12px', fontWeight: 700, cursor: 'pointer' } },
        el(RefreshCw, { size: 13 }), ' Refresh Live'
      ) : null
    )
  );
    const getBadgeTone = (label) => {
    const s = String(label || '').toLowerCase();
    if (s.includes('highly') || s.includes('high stability') || s.includes('undervalued') || s.includes('growing') || s.includes('strong')) {
      return { bg: '#DCFCE7', color: '#15803D', border: '#86EFAC' };
    }
    if (s.includes('not / low') || s.includes('weak') || s.includes('distressed') || s.includes('negative equity') || s.includes('pressure')) {
      return { bg: '#FEE2E2', color: '#B91C1C', border: '#FCA5A5' };
    }
    return { bg: '#FEF3C7', color: '#B45309', border: '#FCD34D' };
  };

  const highlightsStrip = el('section', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '12px' } },
    [
      { title: 'ML PROFITABILITY', value: ml.profitability_range, sub: ml.confidence_pct + '% RF Confidence' },
      { title: 'FINANCIAL STABILITY', value: debt.stability_status, sub: 'Score: ' + debt.stability_score + ' / 100' },
      { title: 'VALUATION TIER', value: ratios.valuation_tier, sub: 'P/E: ' + (ratios.pe_ratio != null ? ratios.pe_ratio + 'x' : 'N/A') + ' · P/B: ' + (ratios.pb_ratio != null ? ratios.pb_ratio + 'x' : 'N/A') },
      { title: 'GROWTH PROFILE', value: rev.growth_badge, sub: 'Rev YoY: ' + (rev.annual_revenue_growth_pct > 0 ? '+' : '') + rev.annual_revenue_growth_pct + '%' },
      { title: 'OVERALL VERDICT', value: verdict.verdict_badge, sub: 'Module 3 Fundamental Stance' },
    ].map(item => {
      const tone = getBadgeTone(item.value);
      return el('div', { key: item.title, style: { background: tone.bg, border: '1.5px solid ' + tone.border, borderRadius: '14px', padding: '14px 16px', boxShadow: '0 3px 10px rgba(15,23,42,0.04)' } },
        el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '0.8px', color: tone.color, opacity: 0.85, marginBottom: '6px' } }, item.title),
        el('div', { style: { fontSize: '14px', fontWeight: 900, color: tone.color, lineHeight: 1.3 } }, item.value || 'N/A'),
        el('div', { style: { fontSize: '11px', fontWeight: 600, color: tone.color, opacity: 0.85, marginTop: '5px' } }, item.sub)
      );
    })
  );

  const revCard = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(TrendingUp, { size: 17, color: colors.primary }), ' REVENUE & EARNINGS'),
      el('span', { style: { padding: '4px 10px', borderRadius: '20px', fontSize: '11px', fontWeight: 700, background: rev.growth_badge === 'Profitable & Growing' ? colors.greenSoft : colors.amberSoft, color: rev.growth_badge === 'Profitable & Growing' ? colors.green : colors.amber } }, rev.growth_badge)
    ),
    el('div', { style: { display: 'flex', flexDirection: 'column', gap: '11px' } },
      [
        ['Total Revenue (TTM)', rev.total_revenue_formatted],
        ['Annual Revenue YoY Growth', (rev.annual_revenue_growth_pct > 0 ? '+' : '') + rev.annual_revenue_growth_pct + '%', rev.annual_revenue_growth_pct >= 0],
        ['Quarterly Revenue YoY Growth', (rev.quarterly_revenue_growth_pct > 0 ? '+' : '') + rev.quarterly_revenue_growth_pct + '%', rev.quarterly_revenue_growth_pct >= 0],
        ['Net Income (TTM)', rev.net_income_formatted],
        ['Earnings YoY Growth', (rev.earnings_growth_pct > 0 ? '+' : '') + rev.earnings_growth_pct + '%', rev.earnings_growth_pct >= 0],
      ].map(([label, val, isPos]) =>
        el('div', { key: label, style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '9px 12px', background: colors.subPanel, borderRadius: '9px', fontSize: '13px' } },
          el('span', { style: { color: colors.muted } }, label),
          el('span', { style: { fontWeight: 800, color: isPos === undefined ? colors.text : isPos ? colors.green : colors.red } }, val != null ? val : 'N/A')
        )
      )
    )
  );

  const mlCard = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Award, { size: 17, color: colors.primary }), ' PROFITABILITY ANALYSIS (ML)'),
      el('span', { style: { fontSize: '11px', color: colors.subtle, fontWeight: 700 } }, ml.model_used)
    ),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px', marginBottom: '16px' } },
      [['Net Profit Margin', ml.net_margin_pct + '%'], ['Operating Margin', ml.operating_margin_pct + '%'], ['Gross Margin', ml.gross_margin_pct + '%'], ['Return on Equity (ROE)', ml.roe_pct + '%']].map(([lbl, v]) =>
        el('div', { key: lbl, style: { padding: '10px 12px', background: colors.subPanel, borderRadius: '9px', border: '1px solid #E3EAF3' } },
          el('div', { style: { fontSize: '10px', color: colors.muted, fontWeight: 700, textTransform: 'uppercase' } }, lbl),
          el('div', { style: { fontSize: '16px', fontWeight: 800, color: colors.text, marginTop: '4px' } }, v)
        )
      )
    ),
    classProbEntries.length > 0 ? el('div', { style: { paddingTop: '6px' } },
      el('div', { style: { fontSize: '11px', fontWeight: 700, color: colors.muted, marginBottom: '8px' } }, 'RANDOM FOREST CLASS PROBABILITIES'),
      classProbEntries.map(([clsName, prob]) => {
        const isWinner = clsName === ml.profitability_range;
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
    ) : null
  );

  const debtCard = el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(ShieldCheck, { size: 17, color: colors.primary }), ' DEBT & FINANCIAL STABILITY'),
    el('div', { style: { marginBottom: '14px' } },
      el('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: '13px', marginBottom: '6px' } },
        el('span', { style: { color: colors.muted, fontWeight: 600 } }, 'Financial Stability Score'),
        el('span', { style: { fontWeight: 900, color: colors.text } }, debt.stability_score + ' / 100')
      ),
      el('div', { style: { height: '9px', background: '#E6EEF8', borderRadius: '99px', overflow: 'hidden' } },
        el('div', { style: { width: Math.min(100, Math.max(0, Number(debt.stability_score || 0))) + '%', height: '100%', background: stabilityColor, borderRadius: '99px' } })
      ),
      el('div', { style: { marginTop: '10px' } },
        el('span', { style: { display: 'inline-block', padding: '5px 11px', borderRadius: '8px', fontSize: '11px', fontWeight: 800, background: debt.stability_score >= 70 ? colors.greenSoft : colors.amberSoft, color: stabilityColor } }, debt.stability_status)
      )
    ),
    el('div', { style: { display: 'flex', flexDirection: 'column', gap: '9px' } },
      [['Debt-to-Equity (D/E)', debt.debt_to_equity_ratio], ['Current Ratio (Liquidity)', debt.current_ratio], ['Total Debt', debt.total_debt_formatted], ['Stockholders Equity', debt.stockholders_equity_formatted]].map(([lbl, val]) =>
        el('div', { key: lbl, style: { display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: colors.subPanel, borderRadius: '8px', fontSize: '13px' } },
          el('span', { style: { color: colors.muted } }, lbl),
          el('span', { style: { fontWeight: 700, color: colors.text } }, val != null ? val : 'N/A')
        )
      )
    )
  );

  const ratioCard = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '8px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(BarChart3, { size: 17, color: colors.primary }), ' FINANCIAL & VALUATION RATIOS'),
      el('span', { style: { padding: '4px 10px', borderRadius: '8px', fontSize: '11px', fontWeight: 700, background: colors.primarySoft, color: colors.primary } }, ratios.valuation_tier)
    ),
    el('div', { style: { display: 'flex', flexDirection: 'column', gap: '9px' } },
      [['Trailing P/E Ratio', ratios.pe_ratio != null ? ratios.pe_ratio + 'x' : 'N/A'], ['Forward P/E Ratio', ratios.forward_pe != null ? ratios.forward_pe + 'x' : 'N/A'], ['PEG Ratio', ratios.peg_ratio != null ? ratios.peg_ratio : 'N/A'], ['Price-to-Book (P/B)', ratios.pb_ratio != null ? ratios.pb_ratio + 'x' : 'N/A'], ['Return on Equity (ROE)', ratios.roe_pct + '%'], ['Return on Assets (ROA)', ratios.roa_pct + '%']].map(([lbl, val]) =>
        el('div', { key: lbl, style: { display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: colors.subPanel, borderRadius: '8px', fontSize: '13px' } },
          el('span', { style: { color: colors.muted } }, lbl),
          el('span', { style: { fontWeight: 700, color: colors.text } }, val)
        )
      )
    )
  );
  const chartsRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '18px' } },
    yearlyChartData.length > 0 ? el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(History, { size: 17, color: colors.primary }), ' MULTI-YEAR REVENUE & NET INCOME (' + unitLabel + ')'),
      el('div', { style: { width: '100%', height: 250 } },
        el(ResponsiveContainer, null,
          el(ComposedChart, { data: yearlyChartData },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'year', tick: { fontSize: 12, fill: colors.muted } }),
            el(YAxis, { yAxisId: 'left', tick: { fontSize: 11, fill: colors.muted } }),
            el(YAxis, { yAxisId: 'right', orientation: 'right', unit: '%', tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Legend, { wrapperStyle: { fontSize: '12px' } }),
            el(Bar, { yAxisId: 'left', dataKey: 'revenue', name: 'Revenue (' + unitLabel + ')', fill: '#2167E8' }),
            el(Bar, { yAxisId: 'left', dataKey: 'netIncome', name: 'Net Income (' + unitLabel + ')', fill: '#16845B' }),
            el(Line, { yAxisId: 'right', type: 'monotone', dataKey: 'netMargin', name: 'Net Margin (%)', stroke: '#D97706', strokeWidth: 2.5, dot: { r: 4 } })
          )
        )
      )
    ) : null,
    peerChartData.length > 1 ? el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(Users, { size: 17, color: colors.primary }), ' DOMESTIC SECTOR PEER ROE COMPARISON (%)'),
      el('div', { style: { width: '100%', height: 250 } },
        el(ResponsiveContainer, null,
          el(BarChart, { data: peerChartData },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'name', tick: { fontSize: 11, fill: colors.muted } }),
            el(YAxis, { unit: '%', tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, { formatter: val => val + '%' }),
            el(Bar, { dataKey: 'roe', name: 'ROE (%)' },
              peerChartData.map((entry, idx) => el(Cell, { key: idx, fill: entry.isTarget ? '#2167E8' : '#93C5FD' }))
            )
          )
        )
      )
    ) : null
  );

  const histSection = (hist.yearly_table || []).length > 0 ? el('section', { style: cardStyle },
    el('h3', { style: sectionTitleStyle }, el(History, { size: 17, color: colors.primary }), ' HISTORICAL FINANCIAL PERFORMANCE (ANNUAL INCOME STATEMENT)'),
    el('div', { style: { overflowX: 'auto', border: '1px solid #E3EAF3', borderRadius: '10px' } },
      el('table', { style: { width: '100%', borderCollapse: 'collapse', fontSize: '13px', minWidth: '540px' } },
        el('thead', null,
          el('tr', { style: { background: colors.subPanel, color: colors.muted, fontSize: '11px', textAlign: 'left' } },
            ['FISCAL DATE', 'REVENUE', 'REV YOY %', 'NET INCOME', 'NET MARGIN %'].map(h => el('th', { key: h, style: { padding: '12px 14px' } }, h))
          )
        ),
        el('tbody', null,
          hist.yearly_table.map(row =>
            el('tr', { key: row.fiscal_date, style: { borderTop: '1px solid #E3EAF3' } },
              el('td', { style: { padding: '12px 14px', fontWeight: 700, color: colors.text } }, row.fiscal_date),
              el('td', { style: { padding: '12px 14px', fontWeight: 700, color: colors.text } }, row.revenue_formatted),
              el('td', { style: { padding: '12px 14px', fontWeight: 700, color: row.rev_yoy_pct == null ? colors.muted : row.rev_yoy_pct >= 0 ? colors.green : colors.red } }, row.rev_yoy_pct == null ? '—' : (row.rev_yoy_pct > 0 ? '+' : '') + row.rev_yoy_pct + '%'),
              el('td', { style: { padding: '12px 14px', color: colors.text } }, row.net_income_formatted),
              el('td', { style: { padding: '12px 14px', fontWeight: 700, color: colors.text } }, row.net_margin_pct != null ? row.net_margin_pct + '%' : '—')
            )
          )
        )
      )
    )
  ) : null;

  const peerSection = (peer.peers_table || []).length > 0 ? el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Users, { size: 17, color: colors.primary }), ' PEER COMPARISON (' + peer.market + ' • ' + peer.sector + ')'),
      el('span', { style: { fontSize: '12px', fontWeight: 700, color: peer.roe_difference_vs_peers_pct >= 0 ? colors.green : colors.red } }, 'ROE vs. Sector Peers: ' + (peer.roe_difference_vs_peers_pct > 0 ? '+' : '') + peer.roe_difference_vs_peers_pct + '%')
    ),
    el('div', { style: { overflowX: 'auto', border: '1px solid #E3EAF3', borderRadius: '10px' } },
      el('table', { style: { width: '100%', borderCollapse: 'collapse', fontSize: '13px', minWidth: '500px' } },
        el('thead', null,
          el('tr', { style: { background: colors.subPanel, color: colors.muted, fontSize: '11px', textAlign: 'left' } },
            ['TICKER', 'P/E RATIO', 'P/B RATIO', 'ROE %', 'NET MARGIN %'].map(h => el('th', { key: h, style: { padding: '12px 14px' } }, h))
          )
        ),
        el('tbody', null,
          peer.peers_table.map(p =>
            el('tr', { key: p.ticker, style: { borderTop: '1px solid #E3EAF3' } },
              el('td', { style: { padding: '11px 14px', fontWeight: 800, color: colors.primary } }, p.ticker),
              el('td', { style: { padding: '11px 14px', color: colors.text } }, p.pe_ratio != null ? p.pe_ratio : '—'),
              el('td', { style: { padding: '11px 14px', color: colors.text } }, p.pb_ratio != null ? p.pb_ratio : '—'),
              el('td', { style: { padding: '11px 14px', fontWeight: 700, color: colors.text } }, p.roe_pct != null ? p.roe_pct + '%' : '—'),
              el('td', { style: { padding: '11px 14px', color: colors.text } }, p.net_margin_pct != null ? p.net_margin_pct + '%' : '—')
            )
          ),
          peer.peer_averages ? el('tr', { style: { borderTop: '2px solid #E3EAF3', background: colors.primarySoft, fontWeight: 800 } },
            el('td', { style: { padding: '11px 14px', color: colors.text } }, 'Sector Peer Average'),
            el('td', { style: { padding: '11px 14px', color: colors.text } }, peer.peer_averages.avg_pe_ratio != null ? peer.peer_averages.avg_pe_ratio : '—'),
            el('td', { style: { padding: '11px 14px', color: colors.text } }, peer.peer_averages.avg_pb_ratio != null ? peer.peer_averages.avg_pb_ratio : '—'),
            el('td', { style: { padding: '11px 14px', color: colors.primary } }, peer.peer_averages.avg_roe_pct + '%'),
            el('td', { style: { padding: '11px 14px', color: colors.muted } }, '—')
          ) : null
        )
      )
    )
  ) : null;
  const qualitySection = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Database, { size: 17, color: colors.primary }), ' DATA QUALITY & MISSING INFORMATION CHECK'),
      el('span', { style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '5px 11px', borderRadius: '8px', fontSize: '11px', fontWeight: 800, background: quality.missing_count === 0 ? colors.greenSoft : colors.amberSoft, color: quality.missing_count === 0 ? colors.green : colors.amber } },
        el(quality.missing_count === 0 ? CheckCircle2 : AlertTriangle, { size: 13 }),
        ' ' + quality.completeness_status + ' (' + quality.completeness_pct + '%)'
      )
    ),
    el('div', { style: { height: '8px', background: '#E6EEF8', borderRadius: '99px', overflow: 'hidden', marginBottom: '12px' } },
      el('div', { style: { width: (quality.completeness_pct || 0) + '%', height: '100%', background: quality.missing_count === 0 ? colors.green : colors.amber } })
    ),
    (quality.missing_data_flags || []).length > 0
      ? el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' } },
          el('span', { style: { fontSize: '12px', color: colors.muted } }, 'Median-Imputed Fields:'),
          quality.missing_data_flags.map(flag => el('span', { key: flag, style: { padding: '4px 10px', borderRadius: '6px', background: colors.amberSoft, color: '#92400E', fontSize: '11px', fontFamily: 'monospace', fontWeight: 700 } }, flag))
        )
      : el('p', { style: { margin: 0, fontSize: '12px', color: colors.muted } }, 'All tracked financial statement fields were retrieved directly from Yahoo Finance with zero missing values.')
  );

  const verdictSection = el('section', { style: { ...cardStyle, background: 'linear-gradient(180deg, #F7FAFF 0%, #FFFFFF 100%)', borderColor: '#CFE0FA' } },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Sparkles, { size: 17, color: colors.primary }), ' FUNDAMENTAL AGENT VERDICT & KEY TAKEAWAYS'),
      el('span', { style: { padding: '6px 12px', borderRadius: '8px', background: colors.primary, color: '#FFFFFF', fontSize: '11px', fontWeight: 800, letterSpacing: '0.5px' } }, verdict.verdict_badge)
    ),
    el('p', { style: { fontSize: '14px', fontWeight: 600, color: colors.text, lineHeight: 1.6, margin: '0 0 16px' } }, verdict.summary),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' } },
      Object.entries(data.detailed_explanations || {}).map(([key, text]) =>
        el('div', { key: key, style: { padding: '13px 15px', background: colors.panel, border: '1px solid #E3EAF3', borderRadius: '10px' } },
          el('div', { style: { fontSize: '11px', fontWeight: 800, color: colors.primary, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '5px' } }, formatLabel(key)),
          el('div', { style: { fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, text)
        )
      )
    )
  );

  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '22px' } },
    headerSection,
    highlightsStrip,
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '18px' } }, revCard, mlCard),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '18px' } }, debtCard, ratioCard),
    chartsRow,
    histSection,
    peerSection,
    qualitySection,
    verdictSection
  );
}
