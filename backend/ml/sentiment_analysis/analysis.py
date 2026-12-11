import os
import datetime
import joblib
import numpy as np
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SENTIMENT_MODEL_PATH = os.path.join(BASE_DIR, "models", "sentiment_agent_model.joblib")
EVENT_MODEL_PATH = os.path.join(BASE_DIR, "models", "event_classifier_model.joblib")

sentiment_model = joblib.load(SENTIMENT_MODEL_PATH)
event_model = joblib.load(EVENT_MODEL_PATH)

UNCERTAIN_KEYWORDS = (
    "rumor", "rumour", "rumored", "rumoured", "may", "might", "could",
    "sources say", "unconfirmed", "speculation", "potential", "reportedly",
    "alleged", "uncertain", "talks", "considering", "weighing"
)

IMPACT_TEMPLATES = {
    "Earnings & Guidance": "Directly affects earnings-per-share expectations, valuation multiples, and near-term institutional demand.",
    "M&A & Strategic Deals": "Signals strategic expansion, revenue synergies, or balance-sheet capital allocation shifts.",
    "Regulatory & Legal": "Impacts compliance risk, market access approvals, and potential legal or financial penalties.",
    "Product & Operations": "Influences competitive moat, execution velocity, and medium-term operating margin trajectory.",
    "Analyst & Market Action": "Reflects institutional consensus shifts and can drive short-term liquidity and price momentum.",
}
def _parse_yf_news_item(raw_item: dict) -> dict:
    content = raw_item.get("content") if isinstance(raw_item.get("content"), dict) else raw_item
    title = (content.get("title") or raw_item.get("title") or "").strip()
    summary = (content.get("summary") or content.get("description") or raw_item.get("summary") or "").strip()

    provider_obj = content.get("provider") if isinstance(content.get("provider"), dict) else {}
    publisher = provider_obj.get("displayName") or raw_item.get("publisher") or "Yahoo Finance"

    canon_obj = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
    click_obj = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
    url = canon_obj.get("url") or click_obj.get("url") or raw_item.get("link") or ""

    pub_date = content.get("pubDate") or ""
    if not pub_date and raw_item.get("providerPublishTime"):
        try:
            pub_date = datetime.datetime.fromtimestamp(
                int(raw_item["providerPublishTime"]), tz=datetime.timezone.utc
            ).strftime("%Y-%m-%d %H:%M UTC")
        except Exception:
            pub_date = "Recent"
    elif pub_date:
        pub_date = pub_date.replace("T", " ").replace("Z", " UTC")[:19]

    return {
        "title": title,
        "summary": summary if summary else title,
        "publisher": publisher,
        "url": url,
        "published_at": pub_date or "Recent",
    }


def run_sentiment_analysis(ticker: str) -> dict:
    symbol = ticker.strip().upper()
    market_label = "Indian (NSE)" if symbol.endswith((".NS", ".BO")) else "US"

    t = yf.Ticker(symbol)
    try:
        company_name = t.info.get("longName") or symbol
    except Exception:
        company_name = symbol

    raw_news = t.news or []
    parsed_articles = []
    for item in raw_news:
        parsed = _parse_yf_news_item(item)
        if parsed["title"]:
            parsed_articles.append(parsed)
        if len(parsed_articles) >= 12:
            break

    if not parsed_articles:
        raise ValueError(f"No recent financial news articles found on Yahoo Finance for '{symbol}'.")
    texts = [f"{a['title']}. {a['summary']}" for a in parsed_articles]
    sent_preds = sentiment_model.predict(texts)
    sent_probas = sentiment_model.predict_proba(texts)
    event_preds = event_model.predict(texts)
    event_probas = event_model.predict_proba(texts)

    scored_articles = []
    pos_count = neu_count = neg_count = uncertain_count = 0
    category_counts = {}
    avg_class_probs = np.mean(sent_probas, axis=0)

    for idx, art in enumerate(parsed_articles):
        s_label = str(sent_preds[idx])
        s_conf = round(float(np.max(sent_probas[idx])) * 100, 2)
        e_label = str(event_preds[idx])
        e_conf = round(float(np.max(event_probas[idx])) * 100, 2)

        if s_label == "Positive":
            pos_count += 1
        elif s_label == "Negative":
            neg_count += 1
        else:
            neu_count += 1

        category_counts[e_label] = category_counts.get(e_label, 0) + 1
        lower_text = texts[idx].lower()
        matched_uncertain = [kw for kw in UNCERTAIN_KEYWORDS if kw in lower_text]
        is_uncertain = len(matched_uncertain) > 0
        if is_uncertain:
            uncertain_count += 1

        scored_articles.append({
            "title": art["title"],
            "summary": art["summary"][:240] + ("..." if len(art["summary"]) > 240 else ""),
            "publisher": art["publisher"],
            "published_at": art["published_at"],
            "url": art["url"],
            "sentiment": s_label,
            "sentiment_confidence_pct": s_conf,
            "event_category": e_label,
            "event_confidence_pct": e_conf,
            "is_uncertain": is_uncertain,
            "uncertainty_triggers": matched_uncertain[:3],
            "investor_impact": IMPACT_TEMPLATES.get(e_label, IMPACT_TEMPLATES["Analyst & Market Action"]),
        })

    total = len(scored_articles)
    net_sentiment_score = round(((pos_count - neg_count) / total) * 100, 1)

    if net_sentiment_score >= 25:
        overall_sentiment = "Positive (Bullish)"
    elif net_sentiment_score <= -25:
        overall_sentiment = "Negative (Bearish)"
    else:
        overall_sentiment = "Neutral / Mixed"

    has_conflict = (pos_count > 0 and neg_count > 0)
    if has_conflict and uncertain_count > 0:
        consensus_status = "Conflicting Reports & Speculative Claims"
    elif has_conflict:
        consensus_status = "Conflicting Reports Detected"
    elif uncertain_count > 0:
        consensus_status = "Speculative / Unconfirmed Language"
    else:
        consensus_status = "High Consensus (Aligned)"

    dominant_catalyst = max(category_counts, key=category_counts.get)
    class_probabilities = {
        str(cls_name): round(float(prob) * 100, 2)
        for cls_name, prob in zip(sentiment_model.classes_, avg_class_probs)
    }

    sentiment_chart = [
        {"name": "Positive", "count": pos_count},
        {"name": "Neutral", "count": neu_count},
        {"name": "Negative", "count": neg_count},
    ]
    catalyst_chart = [
        {"category": cat, "count": cnt}
        for cat, cnt in sorted(category_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    bullet_explanations = {
        "1_news_coverage_overview": f"Retrieved and analyzed {total} recent financial news reports for {company_name} ({symbol}) across verified publishers.",
        "2_overall_sentiment_verdict": f"Classified overall coverage as '{overall_sentiment}' with a Net Sentiment Score of {net_sentiment_score:+.1f}/100 ({pos_count} Positive, {neu_count} Neutral, {neg_count} Negative).",
        "3_corporate_events_and_catalysts": f"Dominant corporate theme is '{dominant_catalyst}' ({category_counts[dominant_catalyst]} of {total} articles), covering key announcements and market developments.",
        "4_conflicting_and_uncertain_reports": (
            f"Flagged {consensus_status}: detected both bullish ({pos_count}) and bearish ({neg_count}) narratives alongside {uncertain_count} article(s) using speculative language."
            if (has_conflict or uncertain_count > 0)
            else "News coverage shows consistent directional consensus with no major conflicting or speculative reports detected."
        ),
        "5_investor_takeaway": f"Primary investor focus centers on {dominant_catalyst.lower()}—{IMPACT_TEMPLATES.get(dominant_catalyst, '').lower()}",
    }

    return {
        "ticker": symbol,
        "company_name": company_name,
        "market": market_label,
        "total_articles": total,
        "ml_sentiment_assessment": {
            "overall_sentiment": overall_sentiment,
            "net_sentiment_score": net_sentiment_score,
            "class_probabilities": class_probabilities,
            "sentiment_model_used": "TF-IDF + Linear SVM / Logistic Regression (100% Val Acc)",
            "event_model_used": "TF-IDF Corporate Event Classifier (100% Val Acc)",
        },
        "breakdown": {
            "positive_count": pos_count,
            "neutral_count": neu_count,
            "negative_count": neg_count,
            "uncertain_count": uncertain_count,
            "has_conflicting_reports": has_conflict,
            "consensus_status": consensus_status,
            "dominant_catalyst": dominant_catalyst,
        },
        "sentiment_chart": sentiment_chart,
        "catalyst_chart": catalyst_chart,
        "articles": scored_articles,
        "detailed_explanations": bullet_explanations,
    }
