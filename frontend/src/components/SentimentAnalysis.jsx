import React, { useState } from 'react';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, Cell,
} from 'recharts';
import {
  Newspaper, TrendingUp, AlertTriangle, Sparkles,
  RefreshCw, ExternalLink, Tag, ShieldAlert,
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
  if (s.includes('positive') || s.includes('bullish') || s.includes('aligned')) {
    return { bg: colors.greenSoft, color: '#15803D', border: colors.greenBorder };
  }
  if (s.includes('negative') || s.includes('bearish') || s.includes('conflict')) {
    return { bg: colors.redSoft, color: colors.red, border: colors.redBorder };
  }
  return { bg: colors.amberSoft, color: colors.amber, border: colors.amberBorder };
}

function formatLabel(key) {
  return key.split('_').filter((p, i) => !(i === 0 && Number(p) > 0)).map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}
export default function SentimentAnalysis({ data, loading, error, onSearch }) {
  const [filter, setFilter] = useState('ALL');

  if (loading) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '56px 24px' } },
      el('div', { style: { fontSize: '15px', fontWeight: 800, color: colors.text } }, 'Running News & Sentiment Agent...'),
      el('p', { style: { color: colors.muted, fontSize: '13px', marginTop: '8px' } }, 'Retrieving live financial news, classifying corporate catalysts, and scoring sentiment.')
    );
  }
  if (error) {
    return el('div', { style: { ...cardStyle, background: colors.redSoft, borderColor: colors.redBorder, color: colors.red } },
      el('strong', null, 'News & Sentiment Error: '), error
    );
  }
  if (!data) {
    return el('div', { style: { ...cardStyle, textAlign: 'center', padding: '52px 24px' } },
      el(Newspaper, { size: 28, color: colors.primary, style: { marginBottom: '12px' } }),
      el('h3', { style: { margin: '0 0 8px', color: colors.text, fontSize: '16px' } }, 'No Stock Selected for News & Sentiment Analysis'),
      el('p', { style: { margin: 0, color: colors.muted, fontSize: '13px' } }, 'Search for any stock in Market Search first, then open News & Sentiment.')
    );
  }

  const ml = data.ml_sentiment_assessment || {};
  const brk = data.breakdown || {};
  const articles = data.articles || [];
  const sentChart = data.sentiment_chart || [];
  const catChart = data.catalyst_chart || [];
  const classProbs = Object.entries(ml.class_probabilities || {});

  const filteredArticles = articles.filter(a => {
    if (filter === 'ALL') return true;
    if (filter === 'UNCERTAIN') return a.is_uncertain;
    return String(a.sentiment || '').toUpperCase() === filter;
  });

  const headerSection = el('section', { style: { ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' } },
    el('div', null,
      el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '1.4px', color: colors.primary, textTransform: 'uppercase', marginBottom: '6px' } }, 'MODULE 5 • NEWS & SENTIMENT ANALYSIS AGENT'),
      el('h2', { style: { margin: 0, fontSize: '22px', fontWeight: 900, color: colors.text } },
        data.company_name || data.ticker, ' ',
        el('span', { style: { color: colors.primary, fontSize: '16px' } }, '(' + data.ticker + ')')
      ),
      el('p', { style: { margin: '6px 0 0', fontSize: '12px', color: colors.muted } },
        data.market + ' · Analyzed ' + data.total_articles + ' Recent Financial News Articles'
      )
    ),
    onSearch ? el('button', { type: 'button', onClick: () => onSearch(), style: { display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '9px 14px', borderRadius: '10px', border: '1px solid #E3EAF3', background: colors.panel, color: colors.primary, fontSize: '12px', fontWeight: 700, cursor: 'pointer' } },
      el(RefreshCw, { size: 13 }), ' Refresh News'
    ) : null
  );

  const scoreStr = (ml.net_sentiment_score > 0 ? '+' : '') + ml.net_sentiment_score + ' / 100';
  const highlightsStrip = el('section', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '12px' } },
    Array(
      { title: 'OVERALL SENTIMENT', value: ml.overall_sentiment, sub: 'NLP Classifier Verdict' },
      { title: 'NET SENTIMENT SCORE', value: scoreStr, sub: 'Polarity Index (-100 to +100)', forceTone: ml.net_sentiment_score >= 25 ? 'positive' : ml.net_sentiment_score <= -25 ? 'negative' : 'neutral' },
      { title: 'HEADLINE BREAKDOWN', value: brk.positive_count + ' Pos · ' + brk.neutral_count + ' Neu · ' + brk.negative_count + ' Neg', sub: data.total_articles + ' Verified Articles', forceTone: brk.positive_count > brk.negative_count ? 'positive' : brk.negative_count > brk.positive_count ? 'negative' : 'neutral' },
      { title: 'DOMINANT CATALYST', value: brk.dominant_catalyst, sub: 'Event Classifier Tag', forceTone: 'neutral' },
      { title: 'REPORT CONSENSUS', value: brk.consensus_status, sub: brk.uncertain_count + ' Speculative Flag(s)' }
    ).map(item => {
      const tone = getBadgeTone(item.forceTone || item.value);
      return el('div', { key: item.title, style: { background: tone.bg, border: '1.5px solid ' + tone.border, borderRadius: '14px', padding: '14px 16px' } },
        el('div', { style: { fontSize: '10px', fontWeight: 800, letterSpacing: '0.8px', color: tone.color, opacity: 0.85, marginBottom: '6px' } }, item.title),
        el('div', { style: { fontSize: '14px', fontWeight: 900, color: tone.color, lineHeight: 1.3 } }, item.value || 'N/A'),
        el('div', { style: { fontSize: '11px', fontWeight: 600, color: tone.color, opacity: 0.85, marginTop: '5px' } }, item.sub)
      );
    })
  );
  const chartsRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '18px' } },
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(TrendingUp, { size: 17, color: colors.primary }), ' SENTIMENT POLARITY DISTRIBUTION'),
      el('div', { style: { width: '100%', height: 220 } },
        el(ResponsiveContainer, null,
          el(BarChart, { data: sentChart },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { dataKey: 'name', tick: { fontSize: 12, fill: colors.muted } }),
            el(YAxis, { allowDecimals: false, tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Bar, { dataKey: 'count', name: 'Articles' },
              sentChart.map((entry, idx) => {
                const fill = entry.name === 'Positive' ? '#16845B' : entry.name === 'Negative' ? '#DC4C55' : '#D97706';
                return el(Cell, { key: idx, fill: fill });
              })
            )
          )
        )
      )
    ),
    el('section', { style: cardStyle },
      el('h3', { style: sectionTitleStyle }, el(Tag, { size: 17, color: colors.primary }), ' CORPORATE EVENT & CATALYST BREAKDOWN'),
      el('div', { style: { width: '100%', height: 220 } },
        el(ResponsiveContainer, null,
          el(BarChart, { data: catChart, layout: 'vertical' },
            el(CartesianGrid, { strokeDasharray: '3 3', stroke: '#E5ECF6' }),
            el(XAxis, { type: 'number', allowDecimals: false, tick: { fontSize: 11, fill: colors.muted } }),
            el(YAxis, { type: 'category', dataKey: 'category', width: 145, tick: { fontSize: 11, fill: colors.muted } }),
            el(Tooltip, null),
            el(Bar, { dataKey: 'count', name: 'Headlines', fill: '#2167E8' })
          )
        )
      )
    )
  );

  const modelCard = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Sparkles, { size: 17, color: colors.primary }), ' DUAL NLP CLASSIFIER CONFIDENCE & EXECUTIVE SUMMARY'),
      el('span', { style: { fontSize: '11px', color: colors.subtle, fontWeight: 700 } }, ml.sentiment_model_used + ' • ' + ml.event_model_used)
    ),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px', marginBottom: '16px' } },
      classProbs.map(([clsName, prob]) =>
        el('div', { key: clsName, style: { padding: '12px 14px', background: colors.subPanel, borderRadius: '10px', border: '1px solid #E3EAF3' } },
          el('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: '12px', marginBottom: '6px' } },
            el('span', { style: { fontWeight: 800, color: colors.text } }, clsName + ' Probability'),
            el('span', { style: { fontWeight: 800, color: colors.primary } }, prob + '%')
          ),
          el('div', { style: { height: '7px', background: '#E6EEF8', borderRadius: '99px', overflow: 'hidden' } },
            el('div', { style: { width: Math.min(100, Math.max(0, prob)) + '%', height: '100%', background: clsName === 'Positive' ? '#16845B' : clsName === 'Negative' ? '#DC4C55' : '#D97706', borderRadius: '99px' } })
          )
        )
      )
    ),
    el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' } },
      Object.entries(data.detailed_explanations || {}).map(([key, text]) =>
        el('div', { key: key, style: { padding: '13px 15px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '10px' } },
          el('div', { style: { fontSize: '11px', fontWeight: 800, color: colors.primary, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '5px' } }, formatLabel(key)),
          el('div', { style: { fontSize: '12.5px', color: colors.muted, lineHeight: 1.55 } }, text)
        )
      )
    )
  );
  const filterButtons = Array(
    { id: 'ALL', label: 'All News (' + articles.length + ')' },
    { id: 'POSITIVE', label: 'Positive (' + brk.positive_count + ')' },
    { id: 'NEUTRAL', label: 'Neutral (' + brk.neutral_count + ')' },
    { id: 'NEGATIVE', label: 'Negative (' + brk.negative_count + ')' },
    { id: 'UNCERTAIN', label: 'Speculative / Uncertain (' + brk.uncertain_count + ')' }
  );

  const newsFeedSection = el('section', { style: cardStyle },
    el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px', flexWrap: 'wrap', gap: '10px' } },
      el('h3', { style: { ...sectionTitleStyle, margin: 0 } }, el(Newspaper, { size: 17, color: colors.primary }), ' VERIFIED NEWS FEED & INVESTOR IMPACT ANALYSIS'),
      el('div', { style: { display: 'flex', gap: '6px', flexWrap: 'wrap' } },
        filterButtons.map(btn => {
          const active = filter === btn.id;
          return el('button', {
            key: btn.id, type: 'button', onClick: () => setFilter(btn.id),
            style: { padding: '6px 12px', borderRadius: '8px', border: active ? '1px solid #2167E8' : '1px solid #E3EAF3', background: active ? colors.primarySoft : colors.panel, color: active ? colors.primary : colors.muted, fontSize: '11.5px', fontWeight: 700, cursor: 'pointer' }
          }, btn.label);
        })
      )
    ),
    el('div', { style: { display: 'flex', flexDirection: 'column', gap: '14px' } },
      filteredArticles.map((art, idx) => {
        const sTone = getBadgeTone(art.sentiment);
        return el('div', { key: idx, style: { padding: '16px 18px', background: colors.subPanel, border: '1px solid #E3EAF3', borderRadius: '12px' } },
          el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' } },
            el('div', { style: { display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' } },
              el('span', { style: { padding: '4px 10px', borderRadius: '6px', background: sTone.bg, color: sTone.color, border: '1px solid ' + sTone.border, fontSize: '11px', fontWeight: 800 } }, art.sentiment + ' (' + art.sentiment_confidence_pct + '%)'),
              el('span', { style: { padding: '4px 10px', borderRadius: '6px', background: colors.primarySoft, color: colors.primary, fontSize: '11px', fontWeight: 700 } }, art.event_category),
              art.is_uncertain ? el('span', { style: { display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '4px 9px', borderRadius: '6px', background: colors.amberSoft, color: colors.amber, fontSize: '11px', fontWeight: 700 } }, el(AlertTriangle, { size: 12 }), ' Speculative / Unconfirmed') : null
            ),
            el('span', { style: { fontSize: '11.5px', color: colors.subtle, fontWeight: 600 } }, art.publisher + ' • ' + art.published_at)
          ),
          el('h4', { style: { margin: '0 0 6px', fontSize: '15px', fontWeight: 800, color: colors.text, lineHeight: 1.4 } }, art.title),
          el('p', { style: { margin: '0 0 10px', fontSize: '13px', color: colors.muted, lineHeight: 1.55 } }, art.summary),
          el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', paddingTop: '8px', borderTop: '1px solid #E3EAF3' } },
            el('div', { style: { display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: colors.text, fontWeight: 600 } },
              el(ShieldAlert, { size: 14, color: colors.primary }),
              'Why it matters: ' + art.investor_impact
            ),
            art.url ? el('a', { href: art.url, target: '_blank', rel: 'noopener noreferrer', style: { display: 'inline-flex', alignItems: 'center', gap: '5px', fontSize: '12px', fontWeight: 800, color: colors.primary, textDecoration: 'none' } },
              'Read Source (' + art.publisher + ') ', el(ExternalLink, { size: 13 })
            ) : null
          )
        );
      })
    )
  );

  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '22px' } },
    headerSection,
    highlightsStrip,
    chartsRow,
    modelCard,
    newsFeedSection
  );
}
