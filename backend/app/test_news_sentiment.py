from app.news_sentiment_agent import classify_sentiment, identify_event_types

def test_positive_sentiment():
    result = classify_sentiment("Company beats earnings estimates and reports record growth")
    assert result["label"] == "positive"

def test_negative_sentiment():
    result = classify_sentiment("Company reports a loss and regulatory investigation")
    assert result["label"] == "negative"

def test_neutral_sentiment():
    result = classify_sentiment("Company schedules its annual shareholder meeting")
    assert result["label"] == "neutral"

def test_event_detection():
    events = identify_event_types("Company announces acquisition after quarterly earnings")
    assert "acquisition" in events
    assert "earnings" in events

if __name__ == "__main__":
    tests = [
        test_positive_sentiment,
        test_negative_sentiment,
        test_neutral_sentiment,
        test_event_detection
    ]
    for test_case in tests:
        test_case()
        print(f"PASS: {test_case.__name__}")
    print("All Module 5 offline tests passed.")
