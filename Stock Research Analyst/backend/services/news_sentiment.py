"""
Module 5: News and Sentiment Analysis Agent Service
- Loads the best trained NLP sentiment pipeline from backend/ml_artifacts/news_sentiment_model.pkl
  (trained strictly on static yiogrdg/FinancialPhraseBank)
- Retrieves recent financial news & official corporate announcements from permitted live sources:
  1. Yahoo Finance Search News API
  2. Yahoo Finance Headline RSS
  3. Google News RSS (Market News & Official Announcements/Exchange Filings)
  4. SEC EDGAR Official Company Filings API (8-K, 10-K, 10-Q, DEF 14A, S-4)
- Classifies each article/announcement sentiment (positive, negative, neutral) + confidence
- Detects Earnings Announcements, Acquisitions/M&A, Regulatory Developments, Capital & Governance events
- Summarizes key corporate events with investor-impact explanations
- Identifies conflicting reports and uncertain/unconfirmed market information
"""
from __future__ import annotations

import asyncio
import email.utils
import html
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import joblib
import numpy as np

# ─── Paths & Caches ──────────────────────────────────────────────────────────
_SERVICE_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _SERVICE_DIR.parent
_PROJECT_ROOT = _BACKEND_DIR.parent

_ARTIFACT_CANDIDATES = [
    _BACKEND_DIR / "ml_artifacts" / "news_sentiment_model.pkl",
    _PROJECT_ROOT / "notebooks" / "news_sentiment_model.pkl",
]

_BUNDLE_CACHE: Optional[Dict[str, Any]] = None
_SEC_TICKERS_CACHE: Dict[str, Any] = {"fetched_at": 0.0, "mapping": {}}
_SEC_USER_AGENT = "StockResearchAnalyst research-agent@stockanalyst.local"
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# Official SEC 8-K item descriptions (helps surface Acquisitions / Earnings / Regulatory filings)
_SEC_8K_ITEMS = {
    "1.01": "Entry into a Material Definitive Agreement",
    "1.02": "Termination of a Material Definitive Agreement",
    "2.01": "Completion of Acquisition or Disposition of Assets",
    "2.02": "Results of Operations and Financial Condition (Earnings)",
    "2.05": "Costs Associated with Exit or Disposal Activities",
    "2.06": "Material Impairments",
    "3.01": "Notice of Delisting or Failure to Satisfy Listing Rule",
    "5.02": "Departure or Election of Directors / Principal Officers",
    "5.07": "Submission of Matters to a Vote of Security Holders",
    "7.01": "Regulation FD Disclosure",
    "8.01": "Other Corporate Events",
    "9.01": "Financial Statements and Exhibits",
}

# ─── Classification Rules (Event Types, Official Sources, Uncertainty) ──────
_EVENT_PATTERNS: List[Tuple[str, str, re.Pattern[str]]] = [
    (
        "acquisition",
        "Acquisition / M&A",
        re.compile(
            r"\b(acquir\w*|acquisition\w*|merger\w*|merge\s+with|buyout\w*|takeover\w*|"
            r"stake\s+in|majority\s+stake|joint\s+venture|divest\w*|spin[\-\s]?off|"
            r"subsidiary|consolidation|deal\s+to\s+buy|strategic\s+purchase|amalgamation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "earnings",
        "Earnings Announcement",
        re.compile(
            r"\b(earnings|quarterly\s+results?|financial\s+results?|q[1-4]\s+(?:results?|fy|earnings|profit|revenue)|"
            r"fy\d{2,4}|revenue\s+(?:grows?|rises?|falls?|drops?|beats?|misses?)|net\s+profit|net\s+income|"
            r"operating\s+margin|ebitda|eps|guidance|outlook|results\s+of\s+operations|annual\s+report)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "regulatory",
        "Regulatory Development",
        re.compile(
            r"\b(sec\s+|sebi|rbi|fda|ftc|doj|cma|eu\s+antitrust|cci|regulator\w*|regulatory|"
            r"antitrust|monopoly|compliance|fine|fined|penalty|penalties|lawsuit\w*|litigation|"
            r"settlement|subpoena|probe|investigation\w*|sanction\w*|tariff\w*|approval|"
            r"clearance|ban\b|directive|policy\s+change|court\s+ruling|delisting)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "capital_action",
        "Dividend & Capital Action",
        re.compile(
            r"\b(dividend\w*|buyback\w*|share\s+repurchase|stock\s+split|bonus\s+issue|"
            r"rights\s+issue|debt\s+offering|bond\s+issue|capital\s+raise|fundraising|ipo\b)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "governance",
        "Leadership & Governance",
        re.compile(
            r"\b(ceo\b|cfo\b|chief\s+executive|board\s+of\s+directors|board\s+meeting|"
            r"annual\s+general\s+meeting|agm\b|shareholder\s+meeting|appoint\w*|resign\w*|proxy\s+statement)\b",
            re.IGNORECASE,
        ),
    ),
]

_OFFICIAL_SOURCE_KEYWORDS = (
    "sec edgar",
    "pr newswire",
    "prnewswire",
    "business wire",
    "businesswire",
    "globenewswire",
    "accesswire",
    "bse",
    "nse",
    "sebi",
    "company",
    "investor relations",
    "rns",
    "regulatory news",
)

_OFFICIAL_TEXT_PATTERN = re.compile(
    r"\b(form\s+(?:8-k|10-q|10-k|6-k|20-f|s-4|def\s*14a)|sec\s+filing|exchange\s+filing|"
    r"regulatory\s+filing|bse\s+filing|nse\s+filing|press\s+release|board\s+approv\w*|"
    r"announces?\s+(?:acquisition|quarterly|q[1-4]|fy|dividend|buyback|appointment|strategic)|"
    r"official\s+statement|declares?\s+dividend)\b",
    re.IGNORECASE,
)

_UNCERTAINTY_PATTERN = re.compile(
    r"\b(may|might|could|reportedly|rumor\w*|rumour\w*|speculat\w*|sources?\s+say|"
    r"people\s+familiar|unconfirmed|considering|exploring|weighing|in\s+talks|"
    r"potential\w*|preliminary|uncertain\w*|uncertainty|unverified|alleged\w*|"
    r"doubt\w*|wait[\-\s]and[\-\s]see|mixed\s+(?:views?|signals?|reaction)|volatile)\b",
    re.IGNORECASE,
)

_STOPWORDS = {
    "stock", "stocks", "share", "shares", "inc", "ltd", "limited", "corp", "corporation",
    "company", "group", "plc", "holdings", "industries", "india", "the", "and", "for",
    "with", "from", "into", "over", "after", "amid", "reports", "says", "news",
    "today", "latest", "market", "markets", "price", "prices", "update", "quarter",
}


# ─── Model Loading & ML Sentiment Inference ──────────────────────────────────
def load_sentiment_bundle() -> Dict[str, Any]:
    """Load the serialized NLP sentiment pipeline trained on FinancialPhraseBank."""
    global _BUNDLE_CACHE
    if _BUNDLE_CACHE is not None:
        return _BUNDLE_CACHE

    for path in _ARTIFACT_CANDIDATES:
        if path.exists():
            _BUNDLE_CACHE = joblib.load(path)
            return _BUNDLE_CACHE

    raise FileNotFoundError(
        "Trained Module 5 sentiment model artifact not found. Run build_and_run_notebook5.py first."
    )


def get_sentiment_model_metadata() -> Dict[str, Any]:
    """Return benchmark metadata for the serialized sentiment model."""
    bundle = load_sentiment_bundle()
    return {
        "model_name": bundle.get("model_name", "Calibrated LinearSVC (TF-IDF Word+Char)"),
        "feature_space": bundle.get("feature_space", "Word+Char TF-IDF"),
        "dataset_name": bundle.get("dataset_name", "yiogrdg/FinancialPhraseBank"),
        "splits": bundle.get("splits", {}),
        "best_metrics": bundle.get("best_metrics", {}),
        "benchmark_results": bundle.get("benchmark_results", []),
        "trained_at": bundle.get("trained_at"),
    }


def _clean_text_for_model(title: str, summary: str = "") -> str:
    """Prepare article title + brief snippet for TF-IDF sentiment prediction."""
    # Remove trailing publisher tag like ' - Reuters' before feeding the headline
    cleaned_title = re.sub(r"\s+[-|]\s+[^-|]{2,45}$", "", title or "").strip()
    cleaned_summary = _strip_html(summary)
    if cleaned_summary and cleaned_summary.lower() != cleaned_title.lower():
        # Combine headline + concise lead context (first 240 chars)
        text = f"{cleaned_title}. {cleaned_summary[:240]}"
    else:
        text = cleaned_title
    return re.sub(r"\s+", " ", text).strip()


def classify_texts_batch(texts: List[str]) -> List[Dict[str, Any]]:
    """Run batch sentiment classification using the serialized best ML pipeline."""
    if not texts:
        return []
    bundle = load_sentiment_bundle()
    pipeline = bundle["pipeline"]
    label_map = bundle.get("label_map", {0: "negative", 1: "neutral", 2: "positive"})

    pred_ids = pipeline.predict(texts)
    if hasattr(pipeline, "predict_proba"):
        probs_matrix = pipeline.predict_proba(texts)
    else:
        probs_matrix = np.zeros((len(texts), 3))
        for idx, pid in enumerate(pred_ids):
            probs_matrix[idx, int(pid)] = 1.0

    results = []
    for pid, probs in zip(pred_ids, probs_matrix):
        pid_int = int(pid)
        prob_dict = {
            label_map[0]: round(float(probs[0]), 4),
            label_map[1]: round(float(probs[1]), 4),
            label_map[2]: round(float(probs[2]), 4),
        }
        results.append({
            "sentiment": label_map[pid_int],
            "confidence": round(float(np.max(probs)), 4),
            "probabilities": prob_dict,
        })
    return results


# ─── Formatting & Parsing Helpers ────────────────────────────────────────────
def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def _parse_datetime(raw: Any) -> Tuple[Optional[str], str, float]:
    """Parse epoch seconds, RFC 2822 RSS date, or ISO date into (iso_str, display_str, sort_ts)."""
    if raw is None or raw == "":
        return None, "Date unavailable", 0.0

    try:
        if isinstance(raw, (int, float)):
            dt = datetime.fromtimestamp(float(raw), tz=timezone.utc)
            return dt.isoformat(), dt.strftime("%Y-%m-%d %H:%M UTC"), dt.timestamp()

        text = str(raw).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.isoformat(), dt.strftime("%Y-%m-%d"), dt.timestamp()

        try:
            dt = email.utils.parsedate_to_datetime(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_utc = dt.astimezone(timezone.utc)
            return dt_utc.isoformat(), dt_utc.strftime("%Y-%m-%d %H:%M UTC"), dt_utc.timestamp()
        except Exception:
            pass

        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(), dt_utc.strftime("%Y-%m-%d %H:%M UTC"), dt_utc.timestamp()
    except Exception:
        return None, str(raw), 0.0


def _clean_company_short_name(company_name: Optional[str], ticker: str) -> str:
    base_ticker = ticker.split(".")[0].upper()
    if not company_name:
        return base_ticker
    cleaned = re.sub(
        r"\b(Inc\.?|Incorporated|Corp\.?|Corporation|Ltd\.?|Limited|PLC|P\.?L\.?C\.?|N\.?V\.?|S\.?A\.?|Co\.?)\b",
        "",
        company_name,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[,.;]+$", "", cleaned).strip()
    return re.sub(r"\s+", " ", cleaned) or base_ticker


def _is_indian_market(ticker: str, market: Optional[str]) -> bool:
    u_tkr = (ticker or "").upper()
    u_mkt = (market or "").upper()
    return u_tkr.endswith(".NS") or u_tkr.endswith(".BO") or u_mkt in {"NSE", "BSE"}


# ─── Live Permitted Source Fetchers ──────────────────────────────────────────
async def _fetch_yahoo_search_news(
    client: httpx.AsyncClient,
    query: str,
) -> List[Dict[str, Any]]:
    url = "https://query2.finance.yahoo.com/v1/finance/search"
    params = {"q": query, "quotesCount": 1, "newsCount": 15, "lang": "en-US"}
    try:
        resp = await client.get(url, params=params, headers={"User-Agent": _BROWSER_UA})
        if resp.status_code != 200:
            return []
        data = resp.json()
        items = []
        for n in data.get("news", []) or []:
            title = (n.get("title") or "").strip()
            link = (n.get("link") or "").strip()
            if not title or not link:
                continue
            iso_dt, disp_dt, ts = _parse_datetime(n.get("providerPublishTime"))
            items.append({
                "title": title,
                "summary": "",
                "source": (n.get("publisher") or "Yahoo Finance").strip(),
                "source_channel": "Yahoo Finance API",
                "source_url": link,
                "published_at": iso_dt,
                "published_display": disp_dt,
                "sort_ts": ts,
                "is_official_hint": False,
            })
        return items
    except Exception:
        return []


def _parse_rss_xml(xml_text: str, channel_label: str, is_official_channel: bool = False) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for item in root.findall(".//item"):
        raw_title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        raw_desc = (item.findtext("description") or "").strip()
        src_el = item.find("source")
        src_name = (src_el.text or "").strip() if src_el is not None and src_el.text else ""

        if not raw_title or not link:
            continue

        title = html.unescape(raw_title)
        if not src_name and " - " in title:
            parts = title.rsplit(" - ", 1)
            if 2 <= len(parts[1]) <= 45:
                title, src_name = parts[0].strip(), parts[1].strip()
        elif src_name and title.endswith(f" - {src_name}"):
            title = title[: -(len(src_name) + 3)].strip()

        desc_clean = _strip_html(raw_desc)
        # Google News RSS description often repeats the title + publisher; avoid noisy duplication
        if desc_clean.lower().startswith(title.lower()[:40]):
            desc_clean = ""

        iso_dt, disp_dt, ts = _parse_datetime(pub_raw)
        items.append({
            "title": title,
            "summary": desc_clean,
            "source": src_name or channel_label,
            "source_channel": channel_label,
            "source_url": link,
            "published_at": iso_dt,
            "published_display": disp_dt,
            "sort_ts": ts,
            "is_official_hint": is_official_channel,
        })
    return items


async def _fetch_yahoo_rss(client: httpx.AsyncClient, ticker: str) -> List[Dict[str, Any]]:
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={urllib.parse.quote(ticker)}&region=US&lang=en-US"
    try:
        resp = await client.get(url, headers={"User-Agent": _BROWSER_UA})
        if resp.status_code != 200:
            return []
        return _parse_rss_xml(resp.text, "Yahoo Finance RSS")
    except Exception:
        return []


async def _fetch_google_news_rss(
    client: httpx.AsyncClient,
    query: str,
    channel_label: str,
    india_locale: bool = False,
    is_official_channel: bool = False,
) -> List[Dict[str, Any]]:
    params = {
        "q": query,
        "hl": "en-IN" if india_locale else "en-US",
        "gl": "IN" if india_locale else "US",
        "ceid": "IN:en" if india_locale else "US:en",
    }
    url = f"https://news.google.com/rss/search?{urllib.parse.urlencode(params)}"
    try:
        resp = await client.get(url, headers={"User-Agent": _BROWSER_UA})
        if resp.status_code != 200:
            return []
        return _parse_rss_xml(resp.text, channel_label, is_official_channel=is_official_channel)
    except Exception:
        return []


async def _get_sec_cik(client: httpx.AsyncClient, base_ticker: str) -> Optional[str]:
    global _SEC_TICKERS_CACHE
    now = time.time()
    clean = base_ticker.upper().replace("-", ".")
    if now - _SEC_TICKERS_CACHE["fetched_at"] > 43200 or not _SEC_TICKERS_CACHE["mapping"]:
        try:
            resp = await client.get(
                "https://www.sec.gov/files/company_tickers.json",
                headers={"User-Agent": _SEC_USER_AGENT},
            )
            if resp.status_code == 200:
                raw_map = resp.json()
                mapping: Dict[str, str] = {}
                for entry in raw_map.values():
                    sym = str(entry.get("ticker", "")).upper()
                    cik = str(entry.get("cik_str", "")).zfill(10)
                    if sym and cik:
                        mapping[sym] = cik
                _SEC_TICKERS_CACHE = {"fetched_at": now, "mapping": mapping}
        except Exception:
            return _SEC_TICKERS_CACHE["mapping"].get(clean)
    return _SEC_TICKERS_CACHE["mapping"].get(clean)


async def _fetch_sec_edgar_filings(
    client: httpx.AsyncClient,
    base_ticker: str,
    company_name: str,
) -> List[Dict[str, Any]]:
    cik = await _get_sec_cik(client, base_ticker)
    if not cik:
        return []

    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    try:
        resp = await client.get(url, headers={"User-Agent": _SEC_USER_AGENT})
        if resp.status_code != 200:
            return []
        data = resp.json()
        recent = (data.get("filings") or {}).get("recent") or {}
        forms = recent.get("form", [])
        filing_dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        descriptions = recent.get("primaryDocDescription", [])
        items_col = recent.get("items", [])

        target_forms = {"8-K", "10-Q", "10-K", "S-4", "DEF 14A", "SC 13D", "6-K", "20-F"}
        results: List[Dict[str, Any]] = []
        cik_int = str(int(cik))

        for i, form in enumerate(forms):
            if form not in target_forms:
                continue
            fdate = filing_dates[i] if i < len(filing_dates) else ""
            acc = accessions[i] if i < len(accessions) else ""
            doc = primary_docs[i] if i < len(primary_docs) else ""
            desc = descriptions[i] if i < len(descriptions) else ""
            raw_items = items_col[i] if i < len(items_col) else ""

            item_notes = []
            if isinstance(raw_items, str) and raw_items:
                for code in [c.strip() for c in raw_items.split(",")]:
                    if code in _SEC_8K_ITEMS:
                        item_notes.append(_SEC_8K_ITEMS[code])
            elif isinstance(raw_items, list):
                for code in raw_items:
                    c = str(code).strip()
                    if c in _SEC_8K_ITEMS:
                        item_notes.append(_SEC_8K_ITEMS[c])

            item_desc = "; ".join(item_notes[:3]) or desc or "Official Corporate Filing"
            if form == "10-Q":
                headline = f"{company_name} files SEC Form 10-Q quarterly financial report ({item_desc})"
            elif form == "10-K":
                headline = f"{company_name} files SEC Form 10-K annual report and financial results"
            elif form == "S-4":
                headline = f"{company_name} files SEC Form S-4 registration for merger or acquisition transaction"
            elif form == "SC 13D":
                headline = f"{company_name} Schedule 13D beneficial ownership / activist stake regulatory filing"
            else:
                headline = f"{company_name} files SEC Form {form}: {item_desc}"

            acc_clean = acc.replace("-", "")
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_clean}/{doc}"
                if acc_clean and doc
                else f"https://www.sec.gov/edgar/browse/?CIK={cik}"
            )
            iso_dt, disp_dt, ts = _parse_datetime(fdate)
            results.append({
                "title": headline,
                "summary": f"Official SEC EDGAR Form {form} disclosure submitted on {fdate}. Items: {item_desc}.",
                "source": "SEC EDGAR Official Filing",
                "source_channel": "SEC EDGAR API",
                "source_url": filing_url,
                "published_at": iso_dt,
                "published_display": disp_dt,
                "sort_ts": ts,
                "is_official_hint": True,
                "sec_form": form,
            })
            if len(results) >= 8:
                break
        return results
    except Exception:
        return []


# ─── Event Extraction, Conflicts, Uncertainties & Summaries ──────────────────
def _extract_event_metadata(item: Dict[str, Any]) -> Tuple[str, List[str], bool]:
    combined = f"{item.get('title', '')} {item.get('summary', '')}"
    src_lower = (item.get("source") or "").lower()

    matched_keys: List[str] = []
    matched_labels: List[str] = []
    for key, label, pattern in _EVENT_PATTERNS:
        if pattern.search(combined):
            matched_keys.append(key)
            matched_labels.append(label)

    is_official = bool(
        item.get("is_official_hint")
        or any(k in src_lower for k in _OFFICIAL_SOURCE_KEYWORDS)
        or _OFFICIAL_TEXT_PATTERN.search(combined)
    )

    if not matched_keys:
        primary_label = "Official Announcement" if is_official else "Market News"
        return primary_label, ["market_news"], is_official

    return matched_labels[0], matched_keys, is_official


def _extract_uncertainty(item: Dict[str, Any]) -> List[str]:
    combined = f"{item.get('title', '')} {item.get('summary', '')}"
    matches = _UNCERTAINTY_PATTERN.findall(combined)
    # Deduplicate preserving order
    seen = set()
    unique: List[str] = []
    for m in matches:
        low = m.lower().strip()
        if low and low not in seen:
            seen.add(low)
            unique.append(low)
    return unique


def _content_tokens(text: str, exclude_tokens: set) -> set:
    words = re.findall(r"[a-z]{3,}", text.lower())
    return {w for w in words if w not in _STOPWORDS and w not in exclude_tokens}


def _detect_conflicts(
    articles: List[Dict[str, Any]],
    short_name: str,
    base_ticker: str,
) -> Dict[str, Any]:
    positives = [a for a in articles if a["sentiment"] == "positive"]
    negatives = [a for a in articles if a["sentiment"] == "negative"]

    exclude = set(re.findall(r"[a-z]{2,}", f"{short_name} {base_ticker}".lower()))
    conflict_pairs: List[Dict[str, Any]] = []
    seen_pairs = set()

    # 1. Check pairs sharing event category or overlapping topic keywords
    for pos in positives:
        pos_tokens = _content_tokens(pos["title"], exclude)
        pos_keys = set(pos.get("event_keys", []))
        for neg in negatives:
            pair_id = (pos["id"], neg["id"])
            if pair_id in seen_pairs:
                continue
            shared_events = [k for k in pos_keys if k in set(neg.get("event_keys", [])) and k != "market_news"]
            shared_words = sorted(pos_tokens & _content_tokens(neg["title"], exclude))

            if shared_events or len(shared_words) >= 2:
                seen_pairs.add(pair_id)
                topic = (
                    pos["primary_event"]
                    if shared_events
                    else f"Topic overlap ({', '.join(shared_words[:3])})"
                )
                conflict_pairs.append({
                    "topic": topic,
                    "positive_article": {
                        "title": pos["title"],
                        "source": pos["source"],
                        "source_url": pos["source_url"],
                        "published_display": pos["published_display"],
                        "confidence": pos["confidence"],
                    },
                    "negative_article": {
                        "title": neg["title"],
                        "source": neg["source"],
                        "source_url": neg["source_url"],
                        "published_display": neg["published_display"],
                        "confidence": neg["confidence"],
                    },
                    "explanation": (
                        f"Coverage on {topic} shows diverging sentiment between "
                        f"{pos['source']} (positive) and {neg['source']} (negative)."
                    ),
                })
                if len(conflict_pairs) >= 4:
                    break
        if len(conflict_pairs) >= 4:
            break

    # 2. If overall news stream has both strong positive and negative items without exact keyword match, still flag macro sentiment divergence
    if not conflict_pairs and positives and negatives:
        top_pos = max(positives, key=lambda x: x["confidence"])
        top_neg = max(negatives, key=lambda x: x["confidence"])
        conflict_pairs.append({
            "topic": "Overall Market Sentiment Divergence",
            "positive_article": {
                "title": top_pos["title"],
                "source": top_pos["source"],
                "source_url": top_pos["source_url"],
                "published_display": top_pos["published_display"],
                "confidence": top_pos["confidence"],
            },
            "negative_article": {
                "title": top_neg["title"],
                "source": top_neg["source"],
                "source_url": top_neg["source_url"],
                "published_display": top_neg["published_display"],
                "confidence": top_neg["confidence"],
            },
            "explanation": (
                f"Recent sources disagree on {base_ticker}'s short-term trajectory: bullish developments "
                f"from {top_pos['source']} coincide with headwinds reported by {top_neg['source']}."
            ),
        })

    if not positives or not negatives:
        severity = "None"
        summary = "No major sentiment conflict detected across retrieved sources."
    elif len(positives) >= 2 and len(negatives) >= 2:
        severity = "High"
        summary = (
            f"Conflicting market narratives detected: {len(positives)} positive reports vs "
            f"{len(negatives)} negative reports across recent coverage."
        )
    else:
        severity = "Moderate"
        summary = (
            f"Mixed coverage detected: {len(positives)} positive vs {len(negatives)} negative "
            f"reports highlight competing catalysts and risks."
        )

    return {
        "conflict_detected": bool(conflict_pairs),
        "severity": severity,
        "positive_count": len(positives),
        "negative_count": len(negatives),
        "summary": summary,
        "conflicts": conflict_pairs,
    }


def _investor_impact_details(
    event_key: str,
    sentiment: str,
    company_name: str,
    count: int,
    official_count: int = 0,
) -> Dict[str, Any]:
    item_word = f"{count} item{'s' if count > 1 else ''}"
    official_note = (
        f" Backed by {official_count} official corporate disclosure(s) or regulatory filing(s)."
        if official_count > 0
        else ""
    )

    if event_key == "acquisition":
        impact = (
            f"Why this matters to investors: Acquisitions or M&A transactions ({item_word}) "
            f"can expand {company_name}'s total addressable market, cross-selling scale, and competitive moat, "
            "while directly influencing capital allocation through cash outlay, debt financing, or potential equity dilution."
            f"{official_note}"
        )
        catalysts = [
            "Revenue expansion, product/tech synergy, and faster market-share consolidation",
            "Valuation impact depends on deal multiple paid vs. projected EPS accretion timeline",
            "Monitor regulatory antitrust clearance, financing terms, and post-merger integration execution",
        ]
        risk_watch = "Key Risk: Overpayment, integration delays, goodwill impairment, or unexpected leverage."
    elif event_key == "earnings":
        if sentiment == "positive":
            tone = "earnings beats and margin resilience typically drive upward EPS revisions and valuation multiple expansion"
        elif sentiment == "negative":
            tone = "revenue softness, margin compression, or cautious guidance can trigger downward estimate revisions"
        else:
            tone = "quarterly filings reset baseline revenue growth, profitability, cash-flow durability, and forward guidance"
        impact = (
            f"Why this matters to investors: Earnings disclosures ({item_word}) directly update fundamental valuation "
            f"assumptions — {tone}.{official_note}"
        )
        catalysts = [
            "Top-line revenue growth vs. consensus and segment-level demand momentum",
            "Operating/gross margin trajectory and free-cash-flow conversion trends",
            "Management forward guidance, order backlog, and capex commentary",
        ]
        risk_watch = "Key Risk: Forward guidance slowdown, margin pressure, or rising working-capital intensity."
    elif event_key == "regulatory":
        impact = (
            f"Why this matters to investors: Regulatory actions, antitrust scrutiny, or policy approvals ({item_word}) "
            f"can materially alter {company_name}'s licensing permissions, compliance costs, fine exposure, or strategic timeline."
            f"{official_note}"
        )
        catalysts = [
            "Product approvals, spectrum/licensing wins, or case dismissals remove valuation overhang",
            "Antitrust probes or fines can constrain acquisitions, pricing flexibility, or regional expansion",
            "Track court deadlines, regulator commentary, and remediation reserve disclosures",
        ]
        risk_watch = "Key Risk: Financial penalties, forced structural remedies, or prolonged operational delays."
    elif event_key == "capital_action":
        impact = (
            f"Why this matters to investors: Dividends, share buybacks, stock splits, or debt/equity offerings ({item_word}) "
            "reflect management's capital-allocation priorities, free-cash-flow confidence, and per-share ownership yield."
            f"{official_note}"
        )
        catalysts = [
            "Share repurchases reduce float and can support EPS growth alongside cash dividend yield",
            "Bond/equity issuances signal either proactive refinancing or growth capex funding needs",
            "Check payout sustainability against operating cash flow and net-debt leverage",
        ]
        risk_watch = "Key Risk: Equity dilution from new share issuance or higher interest burden on new debt."
    elif event_key == "governance":
        impact = (
            f"Why this matters to investors: Executive transitions, board decisions, or shareholder votes ({item_word}) "
            f"shape {company_name}'s strategic continuity, capital discipline, and corporate governance transparency.{official_note}"
        )
        catalysts = [
            "C-suite appointments or board refreshes can signal strategic pivots or operational restructuring",
            "Proxy votes and AGM resolutions highlight shareholder alignment on pay and governance",
        ]
        risk_watch = "Key Risk: Sudden senior-executive departures or governance disputes creating strategic uncertainty."
    elif event_key == "official":
        impact = (
            f"Why this matters to investors: Verified official company announcements and exchange/SEC filings ({item_word}) "
            f"serve as primary-source disclosures for material contracts, governance actions, and financial updates at {company_name}."
        )
        catalysts = [
            "Primary-source filings (Form 8-K, 10-Q, 10-K, BSE/NSE announcements) carry the highest factual reliability",
            "Cross-check filing dates and Form items against secondary media commentary to filter speculation",
        ]
        risk_watch = "Key Watchpoint: Review Exhibits and Item disclosures for material debt, impairment, or litigation clauses."
    else:
        impact = (
            f"Why this matters to investors: Recent market coverage ({item_word}) shapes near-term institutional "
            f"and retail sentiment, trading liquidity, and sector valuation positioning around {company_name}."
        )
        catalysts = [
            "Track sector-wide demand shifts, analyst price-target revisions, and competitive product launches",
            "Compare headline tone against upcoming earnings and official regulatory filings",
        ]
        risk_watch = "Key Watchpoint: Separate short-term price noise from verified fundamental catalysts."

    return {
        "investor_impact": impact,
        "investor_catalysts": catalysts,
        "risk_watch": risk_watch,
    }


def _build_corporate_event_summaries(
    articles: List[Dict[str, Any]],
    company_name: str,
) -> List[Dict[str, Any]]:
    groups: List[Tuple[str, str]] = [
        ("acquisition", "Acquisition / M&A Activity"),
        ("earnings", "Earnings & Financial Results"),
        ("regulatory", "Regulatory & Compliance Developments"),
        ("capital_action", "Dividends & Capital Actions"),
        ("governance", "Leadership & Governance Changes"),
        ("official", "Official Company Announcements & Filings"),
    ]
    summaries: List[Dict[str, Any]] = []

    for key, display_title in groups:
        if key == "official":
            matched = [a for a in articles if a["is_official_announcement"]]
        else:
            matched = [a for a in articles if key in a["event_keys"]]
        if not matched:
            continue

        top = matched[0]
        pos_c = sum(1 for a in matched if a["sentiment"] == "positive")
        neg_c = sum(1 for a in matched if a["sentiment"] == "negative")
        neu_c = sum(1 for a in matched if a["sentiment"] == "neutral")
        official_c = sum(1 for a in matched if a["is_official_announcement"])
        dom_sent = "positive" if pos_c > neg_c else ("negative" if neg_c > pos_c else "neutral")

        # Synthesize up to 3 distinct headlines into a coherent corporate event summary
        unique_titles: List[str] = []
        seen_t = set()
        for a in matched:
            t_clean = a["title"].strip().rstrip(".")
            t_norm = re.sub(r"[^a-z0-9]", "", t_clean.lower())[:55]
            if t_norm and t_norm not in seen_t:
                seen_t.add(t_norm)
                unique_titles.append(t_clean)
            if len(unique_titles) >= 3:
                break

        synth_parts = [f"Primary development: {unique_titles[0]} ({top['source']}, {top['published_display']})."]
        if len(unique_titles) > 1:
            synth_parts.append(f"Additional reporting notes: {'; '.join(unique_titles[1:])}.")
        if official_c > 0 and key != "official":
            synth_parts.append(f"Includes {official_c} official filing/announcement disclosure(s).")
        synth = " ".join(synth_parts)

        impact_details = _investor_impact_details(key, dom_sent, company_name, len(matched), official_c)

        summaries.append({
            "event_key": key,
            "event_title": display_title,
            "count": len(matched),
            "official_count": official_c,
            "dominant_sentiment": dom_sent,
            "sentiment_breakdown": {"positive": pos_c, "neutral": neu_c, "negative": neg_c},
            "lead_headline": top["title"],
            "summary": synth,
            "source": top["source"],
            "source_url": top["source_url"],
            "published_display": top["published_display"],
            "investor_impact": impact_details["investor_impact"],
            "investor_catalysts": impact_details["investor_catalysts"],
            "risk_watch": impact_details["risk_watch"],
            "highlights": [
                {
                    "title": a["title"],
                    "source": a["source"],
                    "source_url": a["source_url"],
                    "published_display": a["published_display"],
                    "sentiment": a["sentiment"],
                    "confidence": a["confidence"],
                    "is_official": a["is_official_announcement"],
                    "sec_form": a.get("sec_form"),
                }
                for a in matched[:4]
            ],
        })

    # Fallback: if no specialized M&A/Earnings/Regulatory/Filing cluster matched, summarize overall corporate news
    if not summaries and articles:
        top = articles[0]
        pos_c = sum(1 for a in articles if a["sentiment"] == "positive")
        neg_c = sum(1 for a in articles if a["sentiment"] == "negative")
        neu_c = sum(1 for a in articles if a["sentiment"] == "neutral")
        dom_sent = "positive" if pos_c > neg_c else ("negative" if neg_c > pos_c else "neutral")
        impact_details = _investor_impact_details("market_news", dom_sent, company_name, len(articles), 0)
        summaries.append({
            "event_key": "market_news",
            "event_title": "Broad Corporate & Market Coverage",
            "count": len(articles),
            "official_count": 0,
            "dominant_sentiment": dom_sent,
            "sentiment_breakdown": {"positive": pos_c, "neutral": neu_c, "negative": neg_c},
            "lead_headline": top["title"],
            "summary": (
                f"Lead coverage centers on: {top['title']} ({top['source']}, {top['published_display']})."
                + (f" Secondary coverage includes: {articles[1]['title']}." if len(articles) > 1 else "")
            ),
            "source": top["source"],
            "source_url": top["source_url"],
            "published_display": top["published_display"],
            "investor_impact": impact_details["investor_impact"],
            "investor_catalysts": impact_details["investor_catalysts"],
            "risk_watch": impact_details["risk_watch"],
            "highlights": [
                {
                    "title": a["title"],
                    "source": a["source"],
                    "source_url": a["source_url"],
                    "published_display": a["published_display"],
                    "sentiment": a["sentiment"],
                    "confidence": a["confidence"],
                    "is_official": a["is_official_announcement"],
                    "sec_form": a.get("sec_form"),
                }
                for a in articles[:4]
            ],
        })

    return summaries


def _deduplicate_and_filter(
    raw_items: List[Dict[str, Any]],
    short_name: str,
    base_ticker: str,
) -> List[Dict[str, Any]]:
    name_tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9]{2,}", short_name) if t.lower() not in _STOPWORDS]
    ticker_low = base_ticker.lower()

    deduped: List[Dict[str, Any]] = []
    seen_keys = set()

    # Prioritize SEC EDGAR / official items slightly on ties while still sorting mostly by timestamp
    sorted_raw = sorted(raw_items, key=lambda x: (x.get("sort_ts", 0.0), 1 if x.get("is_official_hint") else 0), reverse=True)

    for item in sorted_raw:
        title = item.get("title", "").strip()
        if not title:
            continue

        norm_key = re.sub(r"[^a-z0-9]", "", title.lower())[:72]
        if norm_key in seen_keys:
            continue

        haystack = f"{title} {item.get('summary', '')}".lower()
        relevant = (
            item.get("source_channel") in {"Yahoo Finance API", "Yahoo Finance RSS", "SEC EDGAR API"}
            or bool(re.search(rf"\b{re.escape(ticker_low)}\b", haystack))
            or any(tok in haystack for tok in name_tokens[:2])
        )
        if not relevant:
            continue

        seen_keys.add(norm_key)
        deduped.append(item)

    return deduped[:30]


def _compute_overall_sentiment(articles: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not articles:
        return {
            "label": "Neutral",
            "score": 0.0,
            "confidence_pct": 0.0,
            "counts": {"positive": 0, "neutral": 0, "negative": 0},
            "percentages": {"positive": 0.0, "neutral": 0.0, "negative": 0.0},
        }

    counts = {
        "positive": sum(1 for a in articles if a["sentiment"] == "positive"),
        "neutral": sum(1 for a in articles if a["sentiment"] == "neutral"),
        "negative": sum(1 for a in articles if a["sentiment"] == "negative"),
    }
    total = len(articles)
    # Net weighted sentiment index in [-100, +100]
    weighted_sum = 0.0
    weight_total = 0.0
    for a in articles:
        polarity = 1.0 if a["sentiment"] == "positive" else (-1.0 if a["sentiment"] == "negative" else 0.0)
        w = max(0.35, float(a["confidence"])) * (1.25 if a["is_official_announcement"] else 1.0)
        weighted_sum += polarity * w
        weight_total += w

    net_score = round((weighted_sum / weight_total) * 100.0, 2) if weight_total else 0.0
    if net_score >= 12.0 or (counts["positive"] > counts["negative"] and counts["positive"] >= counts["neutral"]):
        overall_label = "Positive"
    elif net_score <= -12.0 or (counts["negative"] > counts["positive"] and counts["negative"] >= counts["neutral"]):
        overall_label = "Negative"
    else:
        overall_label = "Neutral"

    avg_conf = round(float(np.mean([a["confidence"] for a in articles])) * 100.0, 1)
    return {
        "label": overall_label,
        "score": net_score,
        "confidence_pct": avg_conf,
        "counts": counts,
        "percentages": {
            "positive": round((counts["positive"] / total) * 100.0, 1),
            "neutral": round((counts["neutral"] / total) * 100.0, 1),
            "negative": round((counts["negative"] / total) * 100.0, 1),
        },
    }


def _build_executive_summary(
    company_name: str,
    ticker: str,
    overall: Dict[str, Any],
    articles: List[Dict[str, Any]],
    event_summaries: List[Dict[str, Any]],
    conflicts: Dict[str, Any],
    uncertain_items: List[Dict[str, Any]],
) -> str:
    if not articles:
        return f"No recent financial news or official disclosures were returned for {company_name} ({ticker}) from permitted sources."

    c = overall["counts"]
    official_count = sum(1 for a in articles if a["is_official_announcement"])
    event_names = [e["event_title"] for e in event_summaries[:3] if e["event_key"] != "official"]
    event_phrase = f" Key catalysts identified include {', '.join(event_names)}." if event_names else ""
    conflict_phrase = (
        f" Conflicting reports were flagged ({conflicts['severity']} severity)."
        if conflicts.get("conflict_detected")
        else " Sentiment across sources is broadly consistent without major contradiction."
    )
    uncertain_phrase = (
        f" {len(uncertain_items)} item(s) contain speculative or unconfirmed phrasing."
        if uncertain_items
        else ""
    )

    return (
        f"Across {len(articles)} recent articles and {official_count} official announcement(s) for "
        f"{company_name} ({ticker}), overall sentiment is {overall['label']} "
        f"({c['positive']} Positive, {c['neutral']} Neutral, {c['negative']} Negative; net score {overall['score']:+.1f})."
        f"{event_phrase}{conflict_phrase}{uncertain_phrase}"
    )


# ─── Main Orchestrator ────────────────────────────────────────────────────────
async def analyze_company_news_and_sentiment(
    ticker: str,
    company_name: Optional[str] = None,
    market: Optional[str] = None,
    sector: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retrieve live financial news + official announcements for a stock, run the
    FinancialPhraseBank-trained best ML sentiment classifier, and compile event summaries,
    investor impact insights, conflicting reports, and uncertainty flags.
    """
    clean_ticker = ticker.strip().upper()
    base_ticker = clean_ticker.split(".")[0]
    short_name = _clean_company_short_name(company_name, clean_ticker)
    full_name = company_name or clean_ticker
    india_mode = _is_indian_market(clean_ticker, market)

    # Queries for permitted RSS sources
    general_query = f'("{short_name}" OR "{base_ticker}") (stock OR shares OR earnings OR acquisition OR regulatory OR results)'
    if india_mode:
        official_query = f'("{short_name}" OR "{base_ticker}") ("BSE" OR "NSE" OR "SEBI" OR "exchange filing" OR "quarterly results" OR "acquisition" OR "board meeting" OR "dividend")'
    else:
        official_query = f'("{short_name}" OR "{base_ticker}") ("SEC filing" OR "8-K" OR "10-Q" OR "press release" OR "announces" OR "acquisition" OR "dividend")'

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        tasks = [
            _fetch_yahoo_search_news(client, clean_ticker),
            _fetch_yahoo_rss(client, clean_ticker),
            _fetch_google_news_rss(client, general_query, "Google News RSS", india_locale=india_mode),
            _fetch_google_news_rss(
                client,
                official_query,
                "Corporate Announcements Feed",
                india_locale=india_mode,
                is_official_channel=False,
            ),
        ]
        if not india_mode:
            tasks.append(_fetch_sec_edgar_filings(client, base_ticker, full_name))

        results = await asyncio.gather(*tasks, return_exceptions=True)

    raw_items: List[Dict[str, Any]] = []
    sources_used = set()
    for res in results:
        if isinstance(res, list) and res:
            raw_items.extend(res)
            for item in res:
                sources_used.add(item["source_channel"])

    # Secondary fallback: if zero items found by strict query, try broad company-name search
    if not raw_items and short_name != base_ticker:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            raw_items = await _fetch_google_news_rss(
                client, f'"{short_name}" stock', "Google News RSS", india_locale=india_mode
            )
            if raw_items:
                sources_used.add("Google News RSS")

    filtered_items = _deduplicate_and_filter(raw_items, short_name, base_ticker)

    # Batch ML Sentiment Classification (FinancialPhraseBank Best Model)
    model_texts = [_clean_text_for_model(i["title"], i.get("summary", "")) for i in filtered_items]
    sentiment_preds = classify_texts_batch(model_texts)

    analyzed_articles: List[Dict[str, Any]] = []
    uncertain_items: List[Dict[str, Any]] = []

    for idx, (item, pred) in enumerate(zip(filtered_items, sentiment_preds), start=1):
        primary_event, event_keys, is_official = _extract_event_metadata(item)
        uncertainty_markers = _extract_uncertainty(item)
        is_uncertain = bool(uncertainty_markers)

        article_obj = {
            "id": f"art-{idx}",
            "title": item["title"],
            "summary": item.get("summary") or "",
            "source": item["source"],
            "source_channel": item["source_channel"],
            "source_url": item["source_url"],
            "published_at": item["published_at"],
            "published_display": item["published_display"],
            "sentiment": pred["sentiment"],
            "confidence": pred["confidence"],
            "probabilities": pred["probabilities"],
            "primary_event": primary_event,
            "event_keys": event_keys,
            "is_official_announcement": is_official,
            "is_uncertain": is_uncertain,
            "uncertainty_markers": uncertainty_markers,
            "sec_form": item.get("sec_form"),
        }
        analyzed_articles.append(article_obj)

        if is_uncertain:
            uncertain_items.append({
                "id": article_obj["id"],
                "title": article_obj["title"],
                "source": article_obj["source"],
                "source_url": article_obj["source_url"],
                "published_display": article_obj["published_display"],
                "sentiment": article_obj["sentiment"],
                "markers": uncertainty_markers,
                "reason": (
                    f"Contains speculative/hedging language ({', '.join(uncertainty_markers[:4])}); "
                    "treat as preliminary until confirmed by an official filing."
                ),
            })

    overall_sentiment = _compute_overall_sentiment(analyzed_articles)
    event_summaries = _build_corporate_event_summaries(analyzed_articles, full_name)
    conflicts = _detect_conflicts(analyzed_articles, short_name, base_ticker)
    model_info = get_sentiment_model_metadata()

    event_counts = {
        "earnings": sum(1 for a in analyzed_articles if "earnings" in a["event_keys"]),
        "acquisitions": sum(1 for a in analyzed_articles if "acquisition" in a["event_keys"]),
        "regulatory": sum(1 for a in analyzed_articles if "regulatory" in a["event_keys"]),
        "capital_actions": sum(1 for a in analyzed_articles if "capital_action" in a["event_keys"]),
        "official_announcements": sum(1 for a in analyzed_articles if a["is_official_announcement"]),
    }

    executive_summary = _build_executive_summary(
        full_name,
        clean_ticker,
        overall_sentiment,
        analyzed_articles,
        event_summaries,
        conflicts,
        uncertain_items,
    )

    return {
        "ticker": clean_ticker,
        "company_name": full_name,
        "market": market or ("NSE" if clean_ticker.endswith(".NS") else "BSE" if clean_ticker.endswith(".BO") else "US"),
        "sector": sector,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "sources_queried": sorted(sources_used) if sources_used else ["Yahoo Finance", "Google News RSS", "SEC EDGAR"],
        "total_articles": len(analyzed_articles),
        "ml_model": model_info,
        "overall_sentiment": overall_sentiment,
        "event_counts": event_counts,
        "executive_summary": executive_summary,
        "corporate_event_summaries": event_summaries,
        "conflicting_reports": conflicts,
        "uncertain_information": {
            "uncertain_count": len(uncertain_items),
            "summary": (
                f"{len(uncertain_items)} retrieved report(s) contain unconfirmed, rumored, or tentative wording."
                if uncertain_items
                else "No strongly speculative or rumor-based wording flagged in the current feed."
            ),
            "items": uncertain_items,
        },
        "articles": analyzed_articles,
        "disclaimer": (
            "News sentiment classifications are generated by an ML model trained on FinancialPhraseBank "
            "and summarize publicly available headlines and official filings for research purposes only."
        ),
    }
