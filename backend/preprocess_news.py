import os
import re
import html
import pandas as pd
import yfinance as yf

os.makedirs("../datasets/news", exist_ok=True)


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)            # Strip HTML tags
    text = re.sub(r"http\S+|www\.\S+", " ", text)   # Remove embedded URLs
    text = re.sub(r"\s+", " ", text).strip()        # Normalize whitespace
    return text


def detect_event_type(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ["earnings", "quarter", "q1", "q2", "q3", "q4", "revenue", "profit", "eps", "results"]):
        return "Earnings"
    if any(k in t for k in ["acquir", "acquisition", "merger", "buyout", "stake", "deal", "takeover"]):
        return "Acquisition / M&A"
    if any(k in t for k in ["sebi", "sec", "regulat", "antitrust", "lawsuit", "fine", "penalty", "probe", "compliance"]):
        return "Regulatory / Legal"
    if any(k in t for k in ["dividend", "buyback", "split", "launch", "partnership", "contract"]):
        return "Corporate Announcement"
    return "General News"


def has_uncertainty(text: str) -> bool:
    t = text.lower()
    cues = ["rumor", "rumour", "unconfirmed", "alleged", "reportedly", "sources say", "may ", "might ", "could ", "uncertain"]
    return any(c in t for c in cues)


# 1. Preprocess Kaggle Labeled Financial Sentiment CSV (if downloaded)
def preprocess_kaggle_csv(raw_path="../datasets/news/data.csv", out_path="../datasets/news/financial_sentiment_clean.csv"):
    if not os.path.exists(raw_path):
        print(f"[Skip] Kaggle file not found at {raw_path}. Download it first if you want to train a custom model.")
        return

    df = pd.read_csv(raw_path, encoding="latin-1")
    # Handle common column names across both Kaggle datasets
    if df.shape[1] == 2:
        df.columns = ["sentiment", "text"] if df.iloc[:, 0].astype(str).str.lower().isin(["positive", "negative", "neutral"]).mean() > 0.5 else ["text", "sentiment"]
    else:
        df = df.rename(columns={"Sentence": "text", "Sentiment": "sentiment"})

    df["text"] = df["text"].apply(clean_text)
    df["sentiment"] = df["sentiment"].astype(str).str.strip().str.lower()
    df = df[df["sentiment"].isin(["positive", "negative", "neutral"])]
    df = df[df["text"].str.len() > 10].drop_duplicates(subset=["text"]).reset_index(drop=True)

    df["event_type"] = df["text"].apply(detect_event_type)
    df["is_uncertain"] = df["text"].apply(has_uncertainty)

    df.to_csv(out_path, index=False)
    print(f"[OK] Saved {len(df)} cleaned labeled rows -> {out_path}")
    print(df["sentiment"].value_counts().to_dict())


# 2. Fetch & Preprocess Live Sample News + Press Releases via yfinance
def fetch_and_preprocess_live_news(symbols=None, out_path="../datasets/news/live_news_sample_clean.csv"):
    if symbols is None:
        symbols = ["RELIANCE.NS", "TCS.NS", "AAPL", "MSFT"]

    rows = []
    for sym in symbols:
        ticker = yf.Ticker(sym)
        try:
            articles = ticker.get_news(count=15, tab="all") or []
        except Exception:
            articles = ticker.news or []

        for item in articles:
            content = item.get("content", item)
            title = clean_text(content.get("title", ""))
            summary = clean_text(content.get("summary", content.get("description", "")))
            pub_date = content.get("pubDate") or content.get("providerPublishTime")
            provider = (content.get("provider") or {}).get("displayName", content.get("publisher", "Yahoo Finance"))
            url = (content.get("canonicalUrl") or {}).get("url") or content.get("link", "")
            content_type = content.get("contentType", "STORY")

            combined = f"{title}. {summary}".strip(". ")
            if not title:
                continue

            rows.append({
                "symbol": sym,
                "title": title,
                "summary": summary,
                "source": provider,
                "url": url,
                "published_at": pub_date,
                "content_type": content_type,
                "event_type": detect_event_type(combined),
                "is_uncertain": has_uncertainty(combined),
            })

    df = pd.DataFrame(rows).drop_duplicates(subset=["symbol", "title"]).reset_index(drop=True)
    df.to_csv(out_path, index=False)
    print(f"[OK] Saved {len(df)} cleaned live news rows -> {out_path}")


if __name__ == "__main__":
    preprocess_kaggle_csv()
    fetch_and_preprocess_live_news()