import crypto from 'node:crypto';
import type { Instrument, NewsArticleItem } from '../../src/types/stockpilot.ts';

function stripHtmlAndControlChars(input: string): string {
  return input
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/[\x00-\x1F\x7F]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function isSafeHttpUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl.trim());
    return parsed.protocol === 'https:' || parsed.protocol === 'http:';
  } catch {
    return false;
  }
}

function hashTitle(title: string): string {
  return crypto
    .createHash('sha256')
    .update(title.toLowerCase().replace(/[^a-z0-9]/g, ''))
    .digest('hex')
    .slice(0, 16);
}

function extractXmlTag(block: string, tag: string): string {
  const regex = new RegExp(`<${tag}[^>]*>([\\s\\S]*?)<\\/${tag}>`, 'i');
  const match = regex.exec(block);
  return match ? stripHtmlAndControlChars(match[1]) : '';
}

export function generateDemoNews(instrument: Instrument): NewsArticleItem[] {
  const retrievedAt = new Date().toISOString();
  const baseDate = new Date('2026-12-06T09:30:00Z');
  const items: Array<{
    headline: string;
    publisher: string;
    offsetDays: number;
    sentiment: NewsArticleItem['sentiment'];
    summary: string;
    rationale: string;
  }> = [
    {
      headline: `${instrument.companyName} reports steady quarterly margin discipline amid sector demand shift [Demo Fixture]`,
      publisher: 'StockPilot Demo Wire',
      offsetDays: 2,
      sentiment: 'positive',
      summary: `Sample demo release summarizing quarterly operating margin resilience and capital expenditure guidance for ${instrument.ticker}.`,
      rationale: 'Operating margin stability and disciplined capex indicate supportive earnings durability in the demo fixture.',
    },
    {
      headline: `Regulatory compliance review highlights elevated cost scrutiny across ${instrument.sector ?? 'sector'} peers [Demo Fixture]`,
      publisher: 'StockPilot Demo Regulatory Feed',
      offsetDays: 5,
      sentiment: 'negative',
      summary: `Sample regulatory update noting industry-wide compliance audits and potential near-term cost headwinds.`,
      rationale: 'Compliance costs and regulatory oversight represent near-term margin risk in the demo scenario.',
    },
    {
      headline: `${instrument.ticker} announces multi-year enterprise partnership expansion [Demo Fixture]`,
      publisher: 'StockPilot Demo Exchange Disclosures',
      offsetDays: 9,
      sentiment: 'positive',
      summary: `Sample corporate announcement detailing strategic commercial expansion without immediate FY guidance revision.`,
      rationale: 'Commercial expansion strengthens medium-term revenue pipeline while leaving near-term guidance unchanged.',
    },
    {
      headline: `Analysts note mixed institutional positioning ahead of upcoming earnings cycle for ${instrument.ticker} [Demo Fixture]`,
      publisher: 'StockPilot Demo Market Brief',
      offsetDays: 12,
      sentiment: 'neutral',
      summary: `Sample market brief highlighting balanced bullish and cautious commentary on valuation multiples.`,
      rationale: 'Balanced viewpoints without directional consensus reflect neutral near-term news flow.',
    },
  ];

  return items.map((item, idx) => {
    const pubDate = new Date(baseDate.getTime() - item.offsetDays * 86400_000).toISOString();
    return {
      id: `demo-news-${idx + 1}`,
      headline: item.headline,
      publisher: item.publisher,
      url: `https://example.com/stockpilot-demo/${encodeURIComponent(instrument.ticker)}/${idx + 1}`,
      publishedAt: pubDate,
      retrievedAt,
      ticker: instrument.ticker,
      summary: item.summary,
      sentiment: item.sentiment,
      rationale: item.rationale,
      relevance: 'high',
      contentHash: hashTitle(item.headline),
    };
  });
}

export async function fetchPermittedNews(
  instrument: Instrument,
  mode: 'live' | 'demo',
): Promise<{
  items: NewsArticleItem[];
  provider: string;
  warnings: string[];
}> {
  if (mode === 'demo') {
    return {
      items: generateDemoNews(instrument),
      provider: 'stockpilot-offline-demo-news',
      warnings: ['Offline Demo Mode active: news items are labeled demo fixtures, not live articles.'],
    };
  }

  const retrievedAt = new Date().toISOString();
  const warnings: string[] = [];
  const queryText = `"${instrument.companyName}" OR ${instrument.ticker} stock`;
  const rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(
    queryText,
  )}&hl=en-US&gl=US&ceid=US:en`;

  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    const resp = await fetch(rssUrl, {
      signal: controller.signal,
      headers: {
        'User-Agent': 'StockPilot-Research-Client/2.0',
        Accept: 'application/rss+xml, application/xml, text/xml',
      },
    });
    clearTimeout(timer);

    if (!resp.ok) {
      throw new Error(`RSS news feed returned HTTP ${resp.status}.`);
    }

    const xml = await resp.text();
    const itemMatches = xml.match(/<item>[\s\S]*?<\/item>/gi) ?? [];
    const seenHashes = new Set<string>();
    const results: NewsArticleItem[] = [];
    const nowMs = Date.now();
    const maxAgeMs = 120 * 24 * 60 * 60 * 1000;

    for (let i = 0; i < itemMatches.length && results.length < 12; i += 1) {
      const block = itemMatches[i];
      const rawTitle = extractXmlTag(block, 'title');
      const link = extractXmlTag(block, 'link');
      const pubDateRaw = extractXmlTag(block, 'pubDate');
      const source = extractXmlTag(block, 'source') || 'Financial News RSS';
      const desc = extractXmlTag(block, 'description');

      if (!rawTitle || !isSafeHttpUrl(link)) continue;

      let publishedAt: string | null = null;
      if (pubDateRaw) {
        const parsed = new Date(pubDateRaw);
        if (!Number.isNaN(parsed.getTime())) {
          // Reject future-dated or >120 day stale articles
          if (parsed.getTime() > nowMs + 86400_000) continue;
          if (nowMs - parsed.getTime() > maxAgeMs) continue;
          publishedAt = parsed.toISOString();
        }
      }

      const cleanHeadline = rawTitle.slice(0, 260);
      const contentHash = hashTitle(cleanHeadline);
      if (seenHashes.has(contentHash)) continue;
      seenHashes.add(contentHash);

      const lower = `${cleanHeadline} ${desc}`.toLowerCase();
      const mentionsTicker =
        lower.includes(instrument.ticker.toLowerCase()) ||
        lower.includes(instrument.companyName.split(' ')[0].toLowerCase());

      results.push({
        id: `rss-${contentHash}`,
        headline: cleanHeadline,
        publisher: source.slice(0, 80),
        url: link,
        publishedAt,
        retrievedAt,
        ticker: instrument.ticker,
        summary: desc ? desc.slice(0, 320) : cleanHeadline,
        sentiment: 'neutral', // Overridden by News & Sentiment Agent
        rationale: 'Awaiting News & Sentiment Agent classification.',
        relevance: mentionsTicker ? 'high' : 'medium',
        contentHash,
      });
    }

    if (results.length === 0) {
      warnings.push(`No recent permitted RSS news items matched ${instrument.companyName} (${instrument.ticker}).`);
    }

    return {
      items: results,
      provider: 'google-news-rss',
      warnings,
    };
  } catch (err) {
    return {
      items: [],
      provider: 'google-news-rss',
      warnings: [
        `News retrieval failed (${err instanceof Error ? err.message : 'network error'}). No articles were fabricated.`,
      ],
    };
  }
}
