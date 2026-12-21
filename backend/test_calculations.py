import technical_analysis

result = technical_analysis.run_technical_agent("RELIANCE.NS", "6mo")
closes = [row["close"] for row in result["chart_data"]]
shown = result["indicators"]


def test_latest_close_matches():
    assert abs(shown["latest_close"] - closes[-1]) < 0.05


def test_sma20_matches():
    expected = sum(closes[-20:]) / 20
    assert abs(shown["sma20"] - expected) < 0.05


def test_sma50_matches():
    expected = sum(closes[-50:]) / 50
    assert abs(shown["sma50"] - expected) < 0.05
    