from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import os
from pathlib import Path
import re
from urllib.parse import quote_plus
import urllib.request
import xml.etree.ElementTree as ET
import joblib
import numpy as np
import pandas as pd
import yfinance as yf


DEFAULT_DATA_DIR = r"C:\Users\sanst_5a1e4f1\Downloads\archive (2)"
DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parent.parent / "notebooks" / "artifacts"


class NewsSentimentAgent:
    """Module 5: News and Sentiment Analysis Agent (no LLM; static dataset + Gradient Boosting model)."""

    POSITIVE_KEYWORDS = {
        "beat", "beats", "surge", "surges", "growth", "profit", "profits", "gain", "gains",
        "upgrade", "upgraded", "outperform", "buy", "record", "strong", "expansion", "expand",
        "win", "wins", "awarded", "partnership", "dividend", "buyback", "approval", "approved",
        "rally", "rallies", "bullish", "exceeds", "exceeded", "boost", "boosts", "acquires",
    }

    NEGATIVE_KEYWORDS = {
        "miss", "misses", "missed", "drop", "drops", "fall", "falls", "loss", "losses",
        "downgrade", "downgraded", "underperform", "sell", "lawsuit", "investigation", "probe",
        "fine", "fined", "penalty", "delay", "delayed", "cut", "cuts", "weak", "decline",
        "declines", "slump", "bearish", "warning", "recall", "layoff", "layoffs", "default",
    }

    EVENT_RULES = [
        ("Earnings & Guidance", [
            "earnings", "quarter", "q1", "q2", "q3", "q4", "fy", "revenue", "profit",
            "eps", "guidance", "results", "dividend", "margin", "forecast",
        ]),
        ("M&A & Partnerships", [
            "acquire", "acquires", "acquisition", "merger", "merge", "stake", "buyout",
            "joint venture", "partnership", "collaboration", "deal", "strategic alliance",
        ]),
        ("Regulatory & Legal", [
            "sec", "sebi", "rbi", "fda", "regulator", "regulatory", "approval", "approved",
            "compliance", "antitrust", "lawsuit", "court", "fine", "penalty", "investigation",
            "probe", "policy", "ban", "clearance",
        ]),
        ("Leadership & Governance", [
            "ceo", "cfo", "cto", "board", "appoints", "appointed", "resigns", "resignation",
            "executive", "management", "chairman", "director",
        ]),
        ("Product & Operations", [
            "launch", "launches", "contract", "order", "expansion", "plant", "facility",
            "ai", "cloud", "patent", "technology", "layoff", "restructuring",
        ]),
    ]

    ANNOUNCEMENT_KEYWORDS = {
        "sec", "sebi", "exchange filing", "press release", "announces", "announced",
        "quarterly results", "financial results", "board meeting", "dividend", "buyback",
        "acquires", "acquisition", "merger", "regulatory", "approval", "appoints", "earnings",
    }

    UNCERTAINTY_KEYWORDS = {
        "rumor", "rumour", "reportedly", "sources say", "unconfirmed", "speculation",
        "may consider", "could", "might", "alleged", "allegedly", "uncertain", "talks",
    }

    def __init__(
        self,
        name: str = "NewsSentimentAgent",
        data_dir: str = DEFAULT_DATA_DIR,
        artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
        gb_model=None,
        gb_scaler=None,
        gb_features=None,
        max_articles: int = 12,
    ):
        self.name = name
        self.data_dir = data_dir
        self.artifact_dir = Path(artifact_dir)
        self.max_articles = max_articles
        self.gb_model = gb_model if gb_model is not None else self._load_artifact("nse_gb_clf_model.joblib")
        self.gb_scaler = gb_scaler if gb_scaler is not None else self._load_artifact("nse_clf_scaler.joblib")
        self.gb_features = gb_features if gb_features is not None else (self._load_artifact("nse_clf_features.joblib") or [])

    def _load_artifact(self, filename: str):
        path = self.artifact_dir / filename
        try:
            if path.exists():
                return joblib.load(path)
        except Exception as exc:
            print(f"Artifact load warning ({filename}): {exc}")
        return None

    @staticmethod
    def normalize_symbol(raw_ticker: str) -> str:
        symbol = raw_ticker.strip().upper()
        for suffix in (".NS", ".BO"):
            if symbol.endswith(suffix):
                symbol = symbol[: -len(suffix)]
        return symbol.removeprefix("STOCK_")

    @staticmethod
    def format_yf_symbol(symbol: str, market: str | None) -> str:
        mkt = (market or "").strip().upper()
        if symbol.endswith(".NS") or symbol.endswith(".BO"):
            return symbol
        if "NSE" in mkt:
            return f"{symbol}.NS"
        if "BSE" in mkt:
            return f"{symbol}.BO"
        return symbol

    def _get_static_market_context(self, symbol: str) -> dict:
        """Reads static Excel context using the same convention as Technical/Fundamental agents."""
        ctx = {
            "has_static_data": False,
            "static_rows": 0,
            "ret_20d_pct": 0.0,
            "vol_20d_pct": 0.0,
            "latest_row": None,
        }
        if not os.path.isdir(self.data_dir):
            return ctx

        df = pd.DataFrame()
        direct_file = os.path.join(self.data_dir, f"Stock_{symbol}.xlsx")
        if os.path.isfile(direct_file):
            try:
                df = pd.read_excel(direct_file)
            except Exception:
                df = pd.DataFrame()
        else:
            frames = []
            for fname in sorted(os.listdir(self.data_dir)):
                if fname.endswith(".xlsx") and not fname.startswith("Index_"):
                    fpath = os.path.join(self.data_dir, fname)
                    try:
                        temp = pd.read_excel(fpath)
                        sym_col = "Symbol" if "Symbol" in temp.columns else ("Ticker" if "Ticker" in temp.columns else None)
                        if sym_col:
                            matched = temp[temp[sym_col].astype(str).str.strip().str.upper() == symbol]
                            if not matched.empty:
                                frames.append(matched)
                    except Exception:
                        continue
            if frames:
                df = pd.concat(frames, ignore_index=True)

        if df.empty:
            return ctx

        df.columns = [str(c).strip() for c in df.columns]
        if "Date" in df.columns:
            df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
            df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)

        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() == "close"), None)
        closes = pd.to_numeric(df[close_col], errors="coerce").dropna() if close_col else pd.Series(dtype=float)

        ret_20d = 0.0
        vol_20d = 0.0
        if len(closes) >= 20 and float(closes.iloc[-20]) != 0:
            ret_20d = round(((float(closes.iloc[-1]) / float(closes.iloc[-20])) - 1.0) * 100.0, 2)
        if len(closes) >= 2:
            rets = closes.pct_change().dropna().tail(20)
            if not rets.empty:
                vol_20d = round(float(rets.std() * np.sqrt(252) * 100.0), 2)

        latest_dict = df.iloc[-1].to_dict() if not df.empty else None

        return {
            "has_static_data": True,
            "static_rows": int(len(df)),
            "ret_20d_pct": ret_20d,
            "vol_20d_pct": vol_20d,
            "latest_row": latest_dict,
        }

    @classmethod
    def _classify_sentiment(cls, text: str) -> tuple[str, float, list[str]]:
        tokens = re.findall(r"[a-z]+", text.lower())
        pos_hits = sorted({t for t in tokens if t in cls.POSITIVE_KEYWORDS})
        neg_hits = sorted({t for t in tokens if t in cls.NEGATIVE_KEYWORDS})

        score = len(pos_hits) - len(neg_hits)
        if score > 0:
            label = "Positive"
        elif score < 0:
            label = "Negative"
        else:
            label = "Neutral"

        total_hits = len(pos_hits) + len(neg_hits)
        polarity = round(score / total_hits, 2) if total_hits > 0 else 0.0
        matched = [f"+{w}" for w in pos_hits] + [f"-{w}" for w in neg_hits]
        return label, polarity, matched

    @classmethod
    def _classify_event(cls, text: str) -> str:
        lower = text.lower()
        for category, keywords in cls.EVENT_RULES:
            if any(kw in lower for kw in keywords):
                return category
        return "General Market News"

    @classmethod
    def _identify_key_categories(cls, articles: list[dict]) -> dict:
        """Explicitly identifies earnings announcements, acquisitions, and regulatory developments."""
        earnings_kw = (
            "earnings", "quarter", "q1", "q2", "q3", "q4", "fy", "revenue",
            "net income", "profit", "eps", "guidance", "results", "dividend", "margin",
        )
        acquisition_kw = (
            "acquire", "acquires", "acquired", "acquisition", "acquiring",
            "merger", "merge", "buyout", "takeover", "stake",
        )
        regulatory_kw = (
            "sec", "sebi", "rbi", "fda", "regulator", "regulatory", "regulation",
            "approval", "approved", "compliance", "antitrust", "lawsuit", "court",
            "fine", "fined", "penalty", "investigation", "probe", "ban", "clearance",
        )

        earnings = []
        acquisitions = []
        regulatory = []

        for art in articles:
            text = f"{art.get('title', '')} {art.get('summary', '')}".lower()
            base_item = {
                "title": art.get("title"),
                "sentiment": art.get("sentiment"),
                "publisher": art.get("publisher"),
                "published_at": art.get("published_at"),
                "url": art.get("url"),
            }
            if any(re.search(rf"\b{re.escape(k)}\b", text) for k in earnings_kw):
                earnings.append({**base_item, "category": "Earnings Announcement"})
            if any(re.search(rf"\b{re.escape(k)}\b", text) for k in acquisition_kw):
                acquisitions.append({**base_item, "category": "Acquisition / M&A"})
            if any(re.search(rf"\b{re.escape(k)}\b", text) for k in regulatory_kw):
                regulatory.append({**base_item, "category": "Regulatory Development"})

        return {
            "earnings": earnings,
            "acquisitions": acquisitions,
            "regulatory": regulatory,
            "counts": {
                "earnings": len(earnings),
                "acquisitions": len(acquisitions),
                "regulatory": len(regulatory),
            },
        }

    @classmethod
    def _is_official_announcement(cls, text: str, publisher: str) -> bool:
        lower = f"{text} {publisher}".lower()
        official_sources = ("pr newswire", "business wire", "globe newswire", "nse", "bse", "sec", "accesswire")
        if any(src in lower for src in official_sources):
            return True
        return any(kw in lower for kw in cls.ANNOUNCEMENT_KEYWORDS)

    @classmethod
    def _has_uncertainty(cls, text: str) -> bool:
        lower = text.lower()
        return any(kw in lower for kw in cls.UNCERTAINTY_KEYWORDS)

    @staticmethod
    def _is_relevant_to_company(art: dict, symbol: str, company_name: str) -> bool:
        haystack = f"{art.get('title', '')} {art.get('summary', '')}".lower()
        sym_low = symbol.lower()
        if re.search(rf"\b{re.escape(sym_low)}\b", haystack):
            return True
        clean_name = re.sub(
            r"\b(inc|corp|corporation|ltd|limited|plc|co|company|holdings)\b\.?",
            "",
            company_name.lower(),
        ).strip()
        brand_tokens = [w for w in re.findall(r"[a-z]{3,}", clean_name)]
        return any(re.search(rf"\b{re.escape(tok)}\b", haystack) for tok in brand_tokens[:2])

    @staticmethod
    def _build_event_impact(category: str, sentiment: str, title: str, summary: str) -> str:
        clean_sum = (summary or "").strip()
        if clean_sum and clean_sum.lower() != title.lower():
            return clean_sum[:210].rstrip(" ,;:") + ("..." if len(clean_sum) > 210 else "")

        impact_map = {
            "Earnings & Guidance": "Tracks revenue, margin, or forward guidance updates.",
            "M&A & Partnerships": "Tracks acquisitions, partnerships, or stake/deal activity.",
            "Regulatory & Legal": "Tracks regulatory approvals, filings, or legal/compliance items.",
            "Leadership & Governance": "Tracks executive or board changes affecting strategy.",
            "Product & Operations": "Tracks product rollouts, contracts, or operational shifts.",
        }
        return f"{impact_map.get(category, 'Notable corporate development in recent coverage.')} ({sentiment})."

    def _score_with_gb_model_or_rules(
        self,
        yf_sym: str,
        total: int,
        pos_count: int,
        neg_count: int,
        static_ctx: dict,
    ) -> tuple[str, float, str, float | None]:
        """Uses nse_gb_clf_model.joblib + nse_clf_features.joblib when available; falls back to rule scoring."""
        rule_net = round((pos_count - neg_count) / total, 2) if total > 0 else 0.0
        if pos_count > neg_count and rule_net >= 0.15:
            rule_sentiment = "Positive"
        elif neg_count > pos_count and rule_net <= -0.15:
            rule_sentiment = "Negative"
        else:
            rule_sentiment = "Neutral"

        if self.gb_model is not None and self.gb_scaler is not None and self.gb_features:
            try:
                df_feat = pd.DataFrame()
                hist = yf.Ticker(yf_sym).history(period="3mo", interval="1d")
                if hist is not None and not hist.empty:
                    df_feat = hist.copy().reset_index()
                    df_feat.columns = [str(c).strip() for c in df_feat.columns]

                latest_row = static_ctx.get("latest_row") or {}
                open_s = pd.to_numeric(df_feat.get("Open"), errors="coerce") if not df_feat.empty else pd.Series(dtype=float)
                high_s = pd.to_numeric(df_feat.get("High"), errors="coerce") if not df_feat.empty else pd.Series(dtype=float)
                low_s = pd.to_numeric(df_feat.get("Low"), errors="coerce") if not df_feat.empty else pd.Series(dtype=float)
                close_s = pd.to_numeric(df_feat.get("Close"), errors="coerce") if not df_feat.empty else pd.Series(dtype=float)
                vol_s = pd.to_numeric(df_feat.get("Volume"), errors="coerce") if not df_feat.empty else pd.Series(dtype=float)

                alias_map = {
                    "Open": open_s,
                    "High": high_s,
                    "Low": low_s,
                    "Close": close_s,
                    "Volume": vol_s,
                    "Total Traded Quantity": vol_s,
                    "TotTrdQty": vol_s,
                    "intraday_range": (high_s - low_s) if (not high_s.empty and not low_s.empty) else pd.Series(dtype=float),
                }

                row_dict = {}
                for col in self.gb_features:
                    if not df_feat.empty and col in df_feat.columns:
                        s = pd.to_numeric(df_feat[col], errors="coerce").ffill().bfill().fillna(0.0)
                        row_dict[col] = float(s.iloc[-1])
                    elif col in alias_map and not alias_map[col].empty:
                        s = pd.to_numeric(alias_map[col], errors="coerce").ffill().bfill().fillna(0.0)
                        row_dict[col] = float(s.iloc[-1])
                    elif col in latest_row:
                        val = pd.to_numeric(latest_row.get(col), errors="coerce")
                        row_dict[col] = 0.0 if pd.isna(val) else float(val)
                    else:
                        row_dict[col] = 0.0

                X_df = (
                    pd.DataFrame([row_dict], columns=self.gb_features)
                    .replace([np.inf, -np.inf], np.nan)
                    .fillna(0.0)
                )
                scaled_row = self.gb_scaler.transform(X_df)
                prob_up = (
                    float(self.gb_model.predict_proba(scaled_row)[0][1])
                    if hasattr(self.gb_model, "predict_proba")
                    else float(self.gb_model.predict(scaled_row)[0])
                )

                model_signal = (prob_up - 0.5) * 2.0
                blended_score = round((0.65 * rule_net) + (0.35 * model_signal), 2)
                if blended_score >= 0.15:
                    sentiment = "Positive"
                elif blended_score <= -0.15:
                    sentiment = "Negative"
                else:
                    sentiment = "Neutral"

                return sentiment, blended_score, "Gradient Boosting + News Rules", round(prob_up * 100.0, 2)
            except Exception as exc:
                print(f"Gradient Boosting scoring fallback warning: {exc}")

        return rule_sentiment, rule_net, "Rule-Based + Static Dataset Context", None

    @staticmethod
    def _build_deterministic_summaries(
        symbol: str,
        company_name: str,
        overall_sentiment: str,
        pos_count: int,
        neu_count: int,
        neg_count: int,
        total: int,
        announcements_count: int,
        corporate_events: list[dict],
        event_breakdown: dict,
        static_ctx: dict,
        gb_prob_up_pct: float | None,
    ) -> tuple[str, str]:
        """Extractive/structured summary without LLMs (synthesizes event categories & key takeaways)."""
        static_note = (
            f" Static dataset has {static_ctx['static_rows']} records (20D return: {static_ctx['ret_20d_pct']:+.2f}%, "
            f"annualized vol: {static_ctx['vol_20d_pct']:.2f}%)."
            if static_ctx.get("has_static_data")
            else ""
        )
        gb_note = f" Gradient Boosting upward probability: {gb_prob_up_pct:.2f}%." if gb_prob_up_pct is not None else ""

        if total > 0:
            exec_sum = (
                f"Across {total} retrieved news items for {company_name} ({symbol}), overall sentiment is {overall_sentiment} "
                f"({pos_count} Positive, {neu_count} Neutral, {neg_count} Negative) with {announcements_count} formal announcement(s) "
                f"and {len(corporate_events)} corporate event(s).{gb_note}{static_note}"
            )
        else:
            exec_sum = f"No recent financial news items were retrieved for {company_name} ({symbol}).{gb_note}{static_note}"

        if corporate_events:
            cat_parts = [f"{cat} ({cnt})" for cat, cnt in event_breakdown.items()]
            top_takeaways = [
                f"{ev['category']}: {ev['why_it_matters']}"
                for ev in corporate_events[:3]
            ]
            ev_sum = (
                f"Corporate event activity for {company_name} ({symbol}) is concentrated in {', '.join(cat_parts)}. "
                + " ".join(top_takeaways)
            )
        else:
            ev_sum = (
                f"No earnings, M&A, regulatory, leadership, or operational events were extracted from recent headlines for {company_name} ({symbol})."
            )

        return exec_sum, ev_sum

    @staticmethod
    def _parse_yf_item(raw: dict) -> dict | None:
        content = raw.get("content") if isinstance(raw.get("content"), dict) else raw
        title = (content.get("title") or "").strip()
        if not title:
            return None
        summary = (content.get("summary") or content.get("description") or "").strip()
        provider = content.get("provider")
        publisher = provider.get("displayName") if isinstance(provider, dict) else (content.get("publisher") or "Yahoo Finance")

        canonical = content.get("canonicalUrl")
        click_url = content.get("clickThroughUrl")
        if isinstance(canonical, dict) and canonical.get("url"):
            url = canonical["url"]
        elif isinstance(click_url, dict) and click_url.get("url"):
            url = click_url["url"]
        else:
            url = content.get("link") or content.get("url") or ""

        pub_raw = content.get("pubDate") or content.get("providerPublishTime")
        published_at = None
        if isinstance(pub_raw, (int, float)):
            published_at = datetime.fromtimestamp(pub_raw, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        elif isinstance(pub_raw, str) and pub_raw.strip():
            published_at = pub_raw.strip()

        return {
            "title": title,
            "summary": summary,
            "publisher": str(publisher).strip(),
            "url": str(url).strip(),
            "published_at": published_at,
            "feed_source": "Yahoo Finance",
        }

    def _fetch_yf_news(self, yf_sym: str) -> tuple[list[dict], str]:
        items = []
        company_name = yf_sym
        try:
            stock = yf.Ticker(yf_sym)
            try:
                info = stock.info or {}
                company_name = info.get("longName") or info.get("shortName") or yf_sym
            except Exception:
                pass
            raw_news = getattr(stock, "news", None) or []
            for entry in raw_news:
                if isinstance(entry, dict):
                    parsed = self._parse_yf_item(entry)
                    if parsed:
                        items.append(parsed)
        except Exception as exc:
            print(f"yfinance news fetch warning for {yf_sym}: {exc}")
        return items, company_name

    def _fetch_google_news_rss(self, query: str) -> list[dict]:
        items = []
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            req = urllib.request.Request(
                rss_url,
                headers={"User-Agent": "Mozilla/5.0 (StockensResearchBot/1.0)"},
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                xml_bytes = resp.read()
            root = ET.fromstring(xml_bytes)
            for item_el in root.findall("./channel/item")[: self.max_articles]:
                title_raw = (item_el.findtext("title") or "").strip()
                link = (item_el.findtext("link") or "").strip()
                pub_date_raw = (item_el.findtext("pubDate") or "").strip()
                source_el = item_el.find("source")
                publisher = (source_el.text or "Google News").strip() if source_el is not None else "Google News"

                title = title_raw
                if " - " in title_raw:
                    parts = title_raw.rsplit(" - ", 1)
                    title = parts[0].strip()
                    if publisher == "Google News" and parts[1].strip():
                        publisher = parts[1].strip()

                published_at = None
                if pub_date_raw:
                    try:
                        dt = parsedate_to_datetime(pub_date_raw)
                        published_at = dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                    except Exception:
                        published_at = pub_date_raw

                if title:
                    items.append({
                        "title": title,
                        "summary": "",
                        "publisher": publisher,
                        "url": link,
                        "published_at": published_at,
                        "feed_source": "Google News RSS",
                    })
        except Exception as exc:
            print(f"Google News RSS warning for '{query}': {exc}")
        return items

    def run(self, raw_ticker: str, market: str | None = None) -> dict:
        symbol = self.normalize_symbol(raw_ticker)
        mkt = (market or "NSE").strip().upper()
        yf_sym = self.format_yf_symbol(symbol, mkt)
        static_ctx = self._get_static_market_context(symbol)

        yf_items, company_name = self._fetch_yf_news(yf_sym)
        search_term = f"{company_name} {symbol} stock news" if company_name != yf_sym else f"{symbol} {mkt} stock news"
        rss_items = self._fetch_google_news_rss(search_term)

        seen_titles = set()
        deduped = []
        for item in yf_items + rss_items:
            norm_title = re.sub(r"\W+", "", item["title"].lower())
            if norm_title and norm_title not in seen_titles:
                seen_titles.add(norm_title)
                deduped.append(item)

        company_specific = [a for a in deduped if self._is_relevant_to_company(a, symbol, company_name)]
        broad_market = [a for a in deduped if a not in company_specific]
        merged_raw = (company_specific + broad_market)[: self.max_articles]

        enriched_articles = []
        announcements = []
        corporate_events = []
        uncertain_or_conflicting = []

        pos_count = 0
        neg_count = 0
        neu_count = 0
        missing_dates = 0

        for art in merged_raw:
            combined_text = f"{art['title']}. {art['summary']}".strip()
            sentiment, polarity, signals = self._classify_sentiment(combined_text)
            event_type = self._classify_event(combined_text)
            is_announcement = self._is_official_announcement(combined_text, art["publisher"])
            is_uncertain = self._has_uncertainty(combined_text)
            is_company_direct = self._is_relevant_to_company(art, symbol, company_name)

            if sentiment == "Positive":
                pos_count += 1
            elif sentiment == "Negative":
                neg_count += 1
            else:
                neu_count += 1

            if not art["published_at"]:
                missing_dates += 1

            record = {
                "title": art["title"],
                "summary": art["summary"] or art["title"],
                "publisher": art["publisher"],
                "feed_source": art["feed_source"],
                "url": art["url"],
                "published_at": art["published_at"] or "Date unavailable",
                "sentiment": sentiment,
                "polarity_score": polarity,
                "sentiment_signals": signals,
                "event_type": event_type,
                "is_official_announcement": is_announcement,
                "is_uncertain": is_uncertain,
                "is_company_direct": is_company_direct,
            }
            enriched_articles.append(record)

            if is_announcement:
                announcements.append({
                    "title": record["title"],
                    "event_type": event_type,
                    "sentiment": sentiment,
                    "publisher": record["publisher"],
                    "published_at": record["published_at"],
                    "url": record["url"],
                })

            if event_type != "General Market News":
                corporate_events.append({
                    "category": event_type,
                    "headline": record["title"],
                    "sentiment": sentiment,
                    "why_it_matters": self._build_event_impact(
                        event_type, sentiment, record["title"], art["summary"]
                    ),
                    "published_at": record["published_at"],
                    "url": record["url"],
                })

            if is_uncertain:
                uncertain_or_conflicting.append(
                    f"Speculative/unconfirmed language detected in: \"{record['title']}\" ({record['publisher']})."
                )

        identified_events = self._identify_key_categories(enriched_articles)

        total = len(enriched_articles)
        overall_sentiment, net_score, scoring_engine, gb_prob_up_pct = self._score_with_gb_model_or_rules(
            yf_sym=yf_sym,
            total=total,
            pos_count=pos_count,
            neg_count=neg_count,
            static_ctx=static_ctx,
        )

        if pos_count > 0 and neg_count > 0:
            uncertain_or_conflicting.insert(
                0,
                f"Conflicting coverage detected: {pos_count} positive headline(s) vs. {neg_count} negative headline(s) in recent news.",
            )
        if len(company_specific) < 3:
            uncertain_or_conflicting.append(
                f"Only {len(company_specific)} headline(s) directly named {symbol}; remaining items reflect broader sector/market news."
            )
        if missing_dates > 0:
            uncertain_or_conflicting.append(
                f"{missing_dates} article(s) lacked verified publication timestamps."
            )

        event_breakdown = {}
        for ev in corporate_events:
            cat = ev["category"]
            event_breakdown[cat] = event_breakdown.get(cat, 0) + 1

        clean_static_ctx = {k: v for k, v in static_ctx.items() if k != "latest_row"}

        executive_summary, corporate_events_summary = self._build_deterministic_summaries(
            symbol=symbol,
            company_name=company_name,
            overall_sentiment=overall_sentiment,
            pos_count=pos_count,
            neu_count=neu_count,
            neg_count=neg_count,
            total=total,
            announcements_count=len(announcements),
            corporate_events=corporate_events,
            event_breakdown=event_breakdown,
            static_ctx=clean_static_ctx,
            gb_prob_up_pct=gb_prob_up_pct,
        )

        sources_used = sorted({a["feed_source"] for a in enriched_articles}) or ["Yahoo Finance", "Google News RSS"]
        if clean_static_ctx.get("has_static_data"):
            sources_used.append(f"Static Dataset ({os.path.basename(self.data_dir)})")

        return {
            "agent": self.name,
            "scoring_engine": scoring_engine,
            "gb_upward_probability_pct": gb_prob_up_pct,
            "ticker": symbol,
            "company_name": company_name,
            "market": mkt,
            "overall_sentiment": overall_sentiment,
            "sentiment_score": net_score,
            "sentiment_breakdown": {
                "total_articles": total,
                "positive": pos_count,
                "neutral": neu_count,
                "negative": neg_count,
                "positive_pct": round((pos_count / total) * 100, 1) if total else 0.0,
                "neutral_pct": round((neu_count / total) * 100, 1) if total else 0.0,
                "negative_pct": round((neg_count / total) * 100, 1) if total else 0.0,
            },
            "static_dataset_context": clean_static_ctx,
            "executive_summary": executive_summary,
            "corporate_events_summary": corporate_events_summary,
            "event_breakdown": event_breakdown,
            "identified_events": identified_events,
            "corporate_events": corporate_events[:8],
            "company_announcements": announcements[:6],
            "conflicting_and_uncertain": uncertain_or_conflicting,
            "articles": enriched_articles,
            "sources_used": sources_used,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "News sentiment and event classifications are informational summaries of public headlines and not investment advice.",
        }