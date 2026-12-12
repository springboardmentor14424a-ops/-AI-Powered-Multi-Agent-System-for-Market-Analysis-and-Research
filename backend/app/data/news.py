"""Financial news headlines and official company announcements for the sentiment agent.

US stocks     FNSPID (offline dataset) + live Yahoo headlines + SEC EDGAR filings (when SEC_USER_AGENT is set)
NSE / BSE     kdave/Indian_Financial_News (offline dataset) + live Yahoo headlines

Preserves publication dates, source links, publisher names, and official announcement flags.
The offline datasets are historical, so the sentiment agent reports the date range it
actually used. Raises DataUnavailable when no source has anything.
"""
import logging
import re
from dataclasses import dataclass, field

import pandas as pd

from ..config import settings
from ..stocks import bse_symbol, provider_symbol
from . import DataUnavailable, data_dir

log = logging.getLogger(__name__)

NEWS_COLUMNS = ["date", "title", "url", "publisher", "summary", "is_official"]

_OFFICIAL_PUBLISHERS = {
    "business wire",
    "pr newswire",
    "globenewswire",
    "accesswire",
    "sec edgar",
    "sec",
    "nse",
    "bse",
}

_8K_ITEM_LABELS = {
    "1.01": "Material Definitive Agreement",
    "1.02": "Termination of Material Agreement",
    "2.01": "Completion of Acquisition or Disposition of Assets",
    "2.02": "Results of Operations and Financial Condition (Earnings)",
    "2.05": "Costs Associated with Exit or Disposal Activities",
    "3.01": "Notice of Delisting or Listing Rule Failure",
    "4.02": "Non-Reliance on Previously Issued Financial Statements",
    "5.02": "Departure/Appointment of Directors or Principal Officers",
    "7.01": "Regulation FD Disclosure",
    "8.01": "Other Corporate Events",
}


@dataclass
class NewsData:
    frame: pd.DataFrame  # columns: date, title (+ url, publisher, summary, is_official); sorted by date
    sources: list[str] = field(default_factory=list)


def _pick(columns, candidates) -> str | None:
    """Case-insensitive first match, so small schema differences don't break loading."""
    lowered = {str(c).lower(): c for c in columns}
    for cand in candidates:
        if cand.lower() in lowered:
            return lowered[cand.lower()]
    return None


def _is_official_source(publisher: str, title: str = "", url: str = "") -> bool:
    pub_low = publisher.strip().lower()
    if any(p in pub_low for p in _OFFICIAL_PUBLISHERS):
        return True
    if "sec.gov/archives/edgar" in url.lower():
        return True
    t_low = title.lower()
    return any(
        kw in t_low
        for kw in ("press release", "form 8-k", "form 10-k", "form 10-q", "sec filing", "exchange filing")
    )


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True).dt.tz_localize(None)
    df["title"] = df["title"].astype(str).str.strip()
    for col, default in (("url", ""), ("publisher", ""), ("summary", "")):
        if col not in df.columns:
            df[col] = default
        else:
            df[col] = df[col].where(df[col].notna(), default).astype(str).str.strip()
    if "is_official" not in df.columns:
        df["is_official"] = False
    else:
        df["is_official"] = df["is_official"].fillna(False).astype(bool)

    df = df.dropna(subset=["date"])
    df = df[df["title"].str.len() > 10]
    # Prefer rows with an official flag or URL when deduplicating identical titles.
    df = df.sort_values(["is_official", "url", "date"], ascending=[False, False, True])
    df = df.drop_duplicates("title", keep="first").sort_values("date")
    return df[NEWS_COLUMNS].reset_index(drop=True)


# ---------------------------------------------------------------- FNSPID (US)

def load_fnspid(ticker: str) -> pd.DataFrame:
    root = data_dir("raw", "fnspid")
    files = sorted(root.rglob("*.csv")) if root.exists() else []
    if not files:
        raise DataUnavailable("FNSPID is not downloaded (run scripts/download_data.py news)")

    cache = data_dir("cache", "news", f"fnspid_{ticker.upper()}.csv")
    newest_raw = max(f.stat().st_mtime for f in files)
    if cache.exists() and cache.stat().st_mtime >= newest_raw:
        return _finish(pd.read_csv(cache))

    parts = []
    for f in files:
        cols = pd.read_csv(f, nrows=0).columns
        sym = _pick(cols, ["Stock_symbol", "symbol", "ticker"])
        title = _pick(cols, ["Article_title", "title", "headline"])
        date = _pick(cols, ["Date", "date", "published"])
        url = _pick(cols, ["Url", "url", "link"])
        pub = _pick(cols, ["Publisher", "publisher", "source"])
        if not (sym and title and date):
            log.warning("Skipping %s: expected symbol/title/date columns, found %s", f.name, list(cols))
            continue
        usecols = [c for c in (sym, title, date, url, pub) if c]
        # Big files are read in chunks so memory stays small.
        for chunk in pd.read_csv(f, usecols=usecols, chunksize=200_000, dtype=str, on_bad_lines="skip"):
            hit = chunk[chunk[sym].str.upper().str.strip() == ticker.upper()]
            if not hit.empty:
                rename = {title: "title", date: "date"}
                if url:
                    rename[url] = "url"
                if pub:
                    rename[pub] = "publisher"
                out_part = hit.rename(columns=rename)
                if "publisher" not in out_part.columns:
                    out_part["publisher"] = "FNSPID"
                out_part["url"] = out_part["url"] if "url" in out_part.columns else ""
                parts.append(out_part[["date", "title", "url", "publisher"]])
    if not parts:
        raise DataUnavailable(f"No FNSPID articles found for {ticker}")

    df = _finish(pd.concat(parts, ignore_index=True))
    if df.empty:
        raise DataUnavailable(f"No usable FNSPID articles for {ticker}")
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache, index=False)  # next time we skip scanning the big file
    except OSError:
        pass
    return df


# --------------------------------------------------- Indian_Financial_News (NSE/BSE)

_LEGAL_SUFFIXES = re.compile(r"\b(limited|ltd|inc|corporation|corp|company|co|plc|the)\b", re.IGNORECASE)


def aliases(company_name: str, ticker: str, market: str) -> list[str]:
    """Names a news article might use for this company ("Reliance Industries Limited"
    -> "Reliance Industries"), plus the NSE symbol when it's distinctive enough."""
    base = _LEGAL_SUFFIXES.sub(" ", re.sub(r"[,.]", " ", company_name))
    base = " ".join(base.split())
    found = {base} if len(base) >= 3 else set()
    if market == "NSE" and len(ticker) >= 3:
        found.add(ticker)
    return sorted(found, key=len, reverse=True)


def load_indian_news(ticker: str, company_name: str, market: str) -> pd.DataFrame:
    root = data_dir("raw", "indian_financial_news")
    files = [p for p in sorted(root.rglob("*")) if p.suffix in {".csv", ".parquet"}] if root.exists() else []
    if not files:
        raise DataUnavailable("Indian_Financial_News is not downloaded (run scripts/download_data.py news)")
    names = aliases(company_name, ticker, market)
    if not names:
        raise DataUnavailable("Company name too short to search the Indian news dataset")
    pattern = r"\b(?:" + "|".join(re.escape(n) for n in names) + r")\b"

    parts = []
    for f in files:
        df = pd.read_parquet(f) if f.suffix == ".parquet" else pd.read_csv(f, dtype=str, on_bad_lines="skip")
        title = _pick(df.columns, ["Title", "headline", "Headline"])
        date = _pick(df.columns, ["Date", "published", "publishedAt", "pubDate", "Time"])
        body = _pick(df.columns, ["Content", "Description", "Summary", "Text"])
        url = _pick(df.columns, ["Url", "url", "link"])
        pub = _pick(df.columns, ["Publisher", "publisher", "source"])
        if not (title and date):
            log.warning("Skipping %s: no title/date columns (found %s)", f.name, list(df.columns))
            continue
        haystack = df[title].fillna("").astype(str)
        if body:
            haystack = haystack + " " + df[body].fillna("").astype(str)
        hit = df[haystack.str.contains(pattern, flags=re.IGNORECASE, regex=True)]
        if not hit.empty:
            rename = {title: "title", date: "date"}
            if body:
                rename[body] = "summary"
            if url:
                rename[url] = "url"
            if pub:
                rename[pub] = "publisher"
            out_part = hit.rename(columns=rename)
            if "publisher" not in out_part.columns:
                out_part["publisher"] = "Indian Financial News"
            if "summary" in out_part.columns:
                out_part["summary"] = out_part["summary"].fillna("").astype(str).str.slice(0, 260)
            parts.append(out_part[[c for c in ("date", "title", "url", "publisher", "summary") if c in out_part.columns]])
    if not parts:
        raise DataUnavailable(f"No articles mentioning {company_name} in the Indian news dataset")
    out = _finish(pd.concat(parts, ignore_index=True))
    if out.empty:
        raise DataUnavailable(f"No usable Indian news articles for {company_name}")
    return out


# ------------------------------------------------------------- live headlines

def _candidate_symbols(symbol: str) -> list[str]:
    candidates = [symbol]
    if symbol.endswith(".BO"):
        eq = bse_symbol(symbol[:-3])
        if eq:
            candidates = [f"{eq}.BO", f"{eq}.NS", symbol]
    return candidates


def fetch_live_news(symbol: str) -> pd.DataFrame:
    """Recent headlines from Yahoo Finance with publication dates, source links, and summaries."""
    import yfinance as yf

    items = []
    last_err = None
    for cand in _candidate_symbols(symbol):
        try:
            got = yf.Ticker(cand).news or []
            if got:
                items = got
                break
        except Exception as e:
            last_err = e
            log.warning("Yahoo Finance news request failed for %s: %s", cand, e)

    if not items and last_err is not None:
        raise DataUnavailable("Could not download live headlines from Yahoo Finance.") from last_err

    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        content = item.get("content") if isinstance(item.get("content"), dict) else None
        if content:
            title = content.get("title")
            when = content.get("pubDate") or content.get("displayTime")
            canon = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
            click = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
            url = canon.get("url") or click.get("url") or ""
            prov = content.get("provider") if isinstance(content.get("provider"), dict) else {}
            publisher = prov.get("displayName") or "Yahoo Finance"
            summary = content.get("summary") or content.get("description") or ""
            is_official = (
                str(content.get("contentType") or "").upper() == "PRESS_RELEASE"
                or _is_official_source(str(publisher), str(title or ""), str(url))
            )
        else:
            title = item.get("title")
            when = item.get("providerPublishTime")
            if isinstance(when, (int, float)):
                when = pd.to_datetime(when, unit="s", utc=True)
            url = item.get("link") or ""
            publisher = item.get("publisher") or "Yahoo Finance"
            summary = item.get("summary") or ""
            is_official = _is_official_source(str(publisher), str(title or ""), str(url))

        if title and when is not None:
            rows.append(
                {
                    "date": when,
                    "title": title,
                    "url": str(url or ""),
                    "publisher": str(publisher or "Yahoo Finance"),
                    "summary": str(summary or "")[:320],
                    "is_official": bool(is_official),
                }
            )
    if not rows:
        raise DataUnavailable("Yahoo Finance returned no headlines")
    df = _finish(pd.DataFrame(rows))
    if df.empty:
        raise DataUnavailable("Yahoo Finance returned no usable headlines")
    return df


# ---------------------------------------------- official SEC EDGAR filings (US)

def parse_sec_submissions(submissions: dict, cik: int, company_name: str, limit: int = 12) -> pd.DataFrame:
    """Convert SEC EDGAR submissions JSON into official company announcement rows."""
    recent = (submissions.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    accessions = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []
    descs = recent.get("primaryDocDescription") or []
    items_list = recent.get("items") or []

    rows = []
    allowed = {"8-K", "10-K", "10-Q", "6-K", "S-4", "DEF 14A"}
    for idx, form in enumerate(forms):
        form_str = str(form or "").strip().upper()
        if form_str not in allowed:
            continue
        fdate = dates[idx] if idx < len(dates) else None
        acc = str(accessions[idx] if idx < len(accessions) else "").replace("-", "")
        doc = str(docs[idx] if idx < len(docs) else "")
        desc = str(descs[idx] if idx < len(descs) else "").strip()
        raw_items = items_list[idx] if idx < len(items_list) else []
        if isinstance(raw_items, str):
            raw_items = [x.strip() for x in raw_items.split(",") if x.strip()]
        item_names = [_8K_ITEM_LABELS[str(code)] for code in (raw_items or []) if str(code) in _8K_ITEM_LABELS]

        detail = "; ".join(item_names) or desc or "Official SEC Filing"
        title = f"{company_name} files Form {form_str}: {detail}"
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{doc}" if (acc and doc) else ""
        if fdate:
            rows.append(
                {
                    "date": fdate,
                    "title": title,
                    "url": url,
                    "publisher": "SEC EDGAR",
                    "summary": f"Official SEC Form {form_str} filing ({detail}).",
                    "is_official": True,
                }
            )
        if len(rows) >= limit:
            break

    if not rows:
        return pd.DataFrame(columns=NEWS_COLUMNS)
    return _finish(pd.DataFrame(rows))


def fetch_sec_announcements(ticker: str, company_name: str) -> pd.DataFrame:
    """Fetch recent official SEC filings (8-K, 10-K, 10-Q, S-4) when SEC_USER_AGENT is set."""
    if not settings.SEC_USER_AGENT:
        return pd.DataFrame(columns=NEWS_COLUMNS)
    from .fundamentals import _cached_json, _sec_get, get_edgar_cik

    cik = get_edgar_cik(ticker)
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    submissions = _cached_json(f"submissions_{cik:010d}.json", lambda: _sec_get(url), max_age_hours=12)
    return parse_sec_submissions(submissions, cik, company_name)


# ---------------------------------------------------------------------- entry

def get_news(market: str, ticker: str, company_name: str) -> NewsData:
    frames, sources, problems = [], [], []

    try:
        if market in ("NASDAQ", "NYSE"):
            df = load_fnspid(ticker)
            sources.append(f"FNSPID dataset ({len(df)} articles, {df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d})")
        else:
            df = load_indian_news(ticker, company_name, market)
            sources.append(f"Indian_Financial_News dataset ({len(df)} articles, {df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d})")
        frames.append(df)
    except DataUnavailable as e:
        problems.append(str(e))

    try:
        df = fetch_live_news(provider_symbol(market, ticker))
        frames.append(df)
        sources.append(f"Yahoo Finance live headlines ({len(df)})")
    except DataUnavailable as e:
        problems.append(str(e))

    if market in ("NASDAQ", "NYSE") and settings.SEC_USER_AGENT:
        try:
            sec_df = fetch_sec_announcements(ticker, company_name)
            if not sec_df.empty:
                frames.append(sec_df)
                sources.append(f"SEC EDGAR official filings ({len(sec_df)})")
        except Exception as e:
            log.info("SEC EDGAR filings unavailable for %s: %s", ticker, e)

    if not frames:
        raise DataUnavailable("No news available: " + "; ".join(p.rstrip(".") for p in problems) + ".")
    merged = _finish(pd.concat(frames, ignore_index=True))
    return NewsData(merged, sources)
