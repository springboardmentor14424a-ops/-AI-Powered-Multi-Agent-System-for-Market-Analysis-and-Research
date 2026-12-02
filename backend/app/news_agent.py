import yfinance as yf


def analyze_news(symbol: str):

    try:
        stock = yf.Ticker(symbol)
        news_items = stock.news

        if not news_items:
            return {
                "error": "No news found for this stock"
            }

        positive_words = [
            "growth", "profit", "success", "gain",
            "rise", "positive", "strong", "upgrade",
            "surge", "record"
        ]

        negative_words = [
            "loss", "decline", "fall", "crash",
            "negative", "weak", "downgrade",
            "risk", "drop", "warning"
        ]

        articles = []
        positive_count = 0
        negative_count = 0

        for item in news_items:

            content = item.get("content", item)
            title = content.get("title", "No title")

            publisher = content.get("provider", {})

            if isinstance(publisher, dict):
                publisher = publisher.get(
                    "displayName", "Unknown"
                )

            text = title.lower()

            positive = sum(
                word in text for word in positive_words
            )

            negative = sum(
                word in text for word in negative_words
            )

            if positive > negative:
                sentiment = "Positive"
                positive_count += 1

            elif negative > positive:
                sentiment = "Negative"
                negative_count += 1

            else:
                sentiment = "Neutral"

            articles.append({
                "title": title,
                "publisher": publisher,
                "sentiment": sentiment
            })

        if positive_count > negative_count:
            overall_sentiment = "Positive"
        elif negative_count > positive_count:
            overall_sentiment = "Negative"
        else:
            overall_sentiment = "Neutral"

        return {
            "analysis_type": "News Analysis",
            "symbol": symbol.upper(),
            "total_articles": len(articles),
            "positive_articles": positive_count,
            "negative_articles": negative_count,
            "overall_sentiment": overall_sentiment,
            "articles": articles
        }

    except Exception as e:
        return {
            "error": f"News analysis failed: {str(e)}"
        }