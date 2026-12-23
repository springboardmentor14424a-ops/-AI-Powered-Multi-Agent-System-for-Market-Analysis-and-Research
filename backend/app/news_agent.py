import yfinance as yf
import re
from datetime import datetime

def analyze_news_impact(text: str, sentiment: str):
    text = text.lower()
    high_impact_words = [
        "merger",
        "acquisition",
        "takeover",
        "fraud",
        "investigation",
        "lawsuit",
        "penalty",
        "bankruptcy",
        "major contract",
        "large contract",
        "quarterly results",
        "record profit",
        "regulatory action",
        "resignation of ceo",
        "leadership change",
        "data breach",
        "cyberattack",
        "business restructuring",
        "stake sale",
        "company buyout"
    ]

    medium_impact_words = [
    "expansion",
    "dividend",
    "partnership",
    "new product",
    "management",
    "revenue growth",
    "earnings",
    "artificial intelligence",
    "ai revenue",
    "technology deal",
    "new client",
    "business deal",
    "investment",
    "capacity expansion",
    "new facility",
    "share buyback",
    "order win",
    "contract renewal",
    "employee hiring",
    "digital transformation"
]

    high_impact = any(word in text for word in high_impact_words)
    medium_impact = any(word in text for word in medium_impact_words)

    if high_impact:
        importance = 9
        impact_level = "High"
    elif medium_impact:
        importance = 6
        impact_level = "Medium"
    else:
        importance = 3
        impact_level = "Low"

    if sentiment == "Positive":
        stock_impact = "Potentially Positive"
    elif sentiment == "Negative":
        stock_impact = "Potentially Negative"
    else:
        stock_impact = "Uncertain"

    return {
        "business_impact": impact_level,
        "potential_stock_impact": stock_impact,
        "importance_score": importance
    }


def classify_news_credibility(publisher: str):
    trusted_publishers = [
        "reuters",
        "bloomberg",
        "cnbc",
        "financial times",
        "economic times",
        "business standard",
        "mint",
        "moneycontrol",
        "the hindu",
        "press trust of india"
    ]

    publisher_lower = publisher.lower()

    if any(source in publisher_lower for source in trusted_publishers):
        return "Recognized Publisher"

    if publisher_lower == "unknown" or not publisher_lower:
        return "Unverified Publisher"

    return "Publisher Not Independently Verified"


def analyze_news(symbol: str):

    try:
        stock = yf.Ticker(symbol)
        news_items = stock.news
        news_retrieved_at = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
        if not news_items:
            return {
                "analysis_type": "News Analysis",
                "symbol": symbol.upper(),
                "total_articles": 0,
                "overall_sentiment": "Unavailable",
                "message": "No news found for this stock",
                "articles": []
            }

        # 1. Get company name
        company_name = ""

        try:
            info = stock.info
            company_name = (
                info.get("longName")
                or info.get("shortName")
                or ""
            )
        except Exception:
            pass

        # Known company aliases as fallback
        company_aliases = {
            "TCS.NS": ["TCS", "Tata Consultancy Services"],
            "INFY.NS": ["Infosys"],
            "WIPRO.NS": ["Wipro"],
            "HDFCBANK.NS": ["HDFC Bank"],
            "ICICIBANK.NS": ["ICICI Bank"],
            "RELIANCE.NS": ["Reliance Industries"],
        }

        aliases = company_aliases.get(symbol.upper(), [])

        if company_name:
            aliases.append(company_name)

        # 2. Sentiment Keywords
        positive_words = [
            "growth", "profit", "success", "gain",
            "rise", "positive", "strong", "upgrade",
            "surge", "record", "increase", "beat",
            "expansion", "recovery", "revenue",
            "outperform", "improved", "higher"
        ]

        negative_words = [
            "loss", "decline", "fall", "crash",
            "negative", "weak", "downgrade",
            "risk", "drop", "warning", "debt",
            "fraud", "lawsuit", "crisis", "miss",
            "investigation", "lower", "cuts",
            "concern", "default"
        ]

        # 3. Corporate Event Keywords
        event_keywords = {
            "Earnings": [
                "earnings", "quarterly results",
                "financial results", "profit results"
            ],
            "Acquisition": ["acquisition", "acquires", "acquired","takeover", "takes over"
            ],
            "Merger": [
                "merger", "merges", "merged"
            ],
            "Regulatory": [
                "regulatory", "investigation",
                "penalty", "compliance"
            ],
            "Expansion": [
                "expansion", "new facility",
                "launches", "new market"
            ],
            "Management": [
                "ceo", "cfo", "resigns",
                "appointed", "management"
            ],
            "Dividend": [
                "dividend", "payout"
            ]
        }

        articles = []

        positive_count = 0
        negative_count = 0
        neutral_count = 0
        rejected_articles = 0

        # 4. Process News Articles
        for item in news_items:

            content = item.get("content", item)

            if not isinstance(content, dict):
                continue

            title = content.get("title", "No title")

            summary = (
                content.get("summary")
                or content.get("description")
                or ""
            )

            text = (title + " " + summary).lower()

            # 5. Company Relevance Filtering

            related_tickers = content.get(
                "relatedTickers", []
            )

            if isinstance(related_tickers, str):
                related_tickers = [related_tickers]

            ticker_match = any(
                str(ticker).upper() == symbol.upper()
                for ticker in related_tickers
            )

            alias_match = False

            for alias in aliases:

                if not alias:
                    continue

                pattern = (
                    r"(?<![a-z0-9])"
                    + re.escape(alias.lower())
                    + r"(?![a-z0-9])"
                )

                if re.search(pattern, text):
                    alias_match = True
                    break

            if not ticker_match and not alias_match:
                rejected_articles += 1
                continue

            # 6. Publisher
            publisher = content.get("provider", {})

            if isinstance(publisher, dict):
                publisher = publisher.get(
                    "displayName", "Unknown"
                )

            # 7. Publication Date
            published_date = content.get("pubDate")

            if published_date:

                try:
                    published_date = datetime.fromisoformat(
                        published_date.replace("Z", "+00:00")
                    ).strftime("%Y-%m-%d %H:%M")

                except (ValueError, AttributeError):
                    published_date = "Date unavailable"

            else:
                published_date = "Date unavailable"

            # 8. Source URL
            url_data = (
                content.get("canonicalUrl")
                or content.get("clickThroughUrl", {})
            )

            if isinstance(url_data, dict):
                article_url = url_data.get("url", "")
            else:
                article_url = ""

            if not article_url:
                article_url = content.get("link", "")

            # 9. Sentiment Analysis
            positive = sum(
                1 for word in positive_words
                if re.search(
                    r"\b" + re.escape(word) + r"\b",
                    text
                )
            )

            negative = sum(
                1 for word in negative_words
                if re.search(
                    r"\b" + re.escape(word) + r"\b",
                    text
                )
            )

            if positive > negative:
                sentiment = "Positive"
                positive_count += 1

            elif negative > positive:
                sentiment = "Negative"
                negative_count += 1

            else:
                sentiment = "Neutral"
                neutral_count += 1

            # 10. Corporate Event Detection
            detected_events = []

            for event, keywords in event_keywords.items():

                if any(
                    re.search(
                        r"\b" + re.escape(word) + r"\b",
                        text
                    )
                    for word in keywords
                ):
                    detected_events.append(event)

            if not detected_events:
                detected_events.append("General News")

            # 11. Advanced News Analysis
            impact_analysis = analyze_news_impact(
                text,
                sentiment
            )

            credibility = classify_news_credibility(
                publisher
            )

            articles.append({
                "title": title,
                "publisher": publisher,
                "published_date": published_date,
                "url": article_url,
                "summary": summary or "No description available",
                "sentiment": sentiment,
                "corporate_events": detected_events,
                "relevance_verified": True,
                "source_available": bool(article_url),
"source_type": "External News Article",
                # Advanced analysis
                "credibility": credibility,
                "business_impact": impact_analysis["business_impact"],
                "potential_stock_impact": impact_analysis["potential_stock_impact"],
                "importance_score": impact_analysis["importance_score"]
            })
        # 11. Overall Sentiment
        total_articles = len(articles)

        if total_articles == 0:

            overall_sentiment = "Unavailable"
            sentiment_message = (
                "No company-relevant news articles found."
            )

        elif positive_count > negative_count:

            overall_sentiment = "Positive"
            sentiment_message = (
                "Relevant news contains more positive "
                "than negative keyword matches."
            )

        elif negative_count > positive_count:

            overall_sentiment = "Negative"
            sentiment_message = (
                "Relevant news contains more negative "
                "than positive keyword matches."
            )

        else:

            overall_sentiment = "Neutral"
            sentiment_message = (
                "Relevant news has balanced or neutral sentiment."
            )

        # 12. Conflicting Reports
        conflicting_reports = (
            positive_count > 0 and negative_count > 0
        )
        # 12. Overall News Impact Summary
        high_impact_count = sum(
            1 for article in articles
            if article["business_impact"] == "High"
        )

        medium_impact_count = sum(
            1 for article in articles
            if article["business_impact"] == "Medium"
        )

        low_impact_count = sum(
            1 for article in articles
            if article["business_impact"] == "Low"
        )

        average_importance = (
            round(
                sum(article["importance_score"] for article in articles)
                / total_articles,
                2
            )
            if total_articles > 0 else 0
        )

        if high_impact_count > 0:
            overall_news_impact = "High"
        elif medium_impact_count > 0:
            overall_news_impact = "Medium"
        elif low_impact_count > 0:
            overall_news_impact = "Low"
        else:
            overall_news_impact = "Unavailable"
        # 13. Final Result
        return {
            "analysis_type": "Company-Relevant News Analysis",
            "symbol": symbol.upper(),
            "company_name": company_name or "Unavailable",
            "news_source": "Yahoo Finance",
"data_provider": "yfinance",
"news_retrieved_at": news_retrieved_at,
            "total_articles": total_articles,
            "rejected_unrelated_articles": rejected_articles,

            "positive_articles": positive_count,
            "negative_articles": negative_count,
            "neutral_articles": neutral_count,

            "overall_sentiment": overall_sentiment,
            "sentiment_explanation": sentiment_message,

            "conflicting_reports": conflicting_reports,
                        # Advanced News Impact Metrics
            "overall_news_impact": overall_news_impact,
            "high_impact_articles": high_impact_count,
            "medium_impact_articles": medium_impact_count,
            "low_impact_articles": low_impact_count,
            "average_importance_score": average_importance,

            "articles": articles,

            "analysis_method": (
                "Company relevance filtering and "
                "keyword-based sentiment analysis"
            )
        }

    except Exception as e:

        return {
            "error": f"News analysis failed: {str(e)}"
        }
