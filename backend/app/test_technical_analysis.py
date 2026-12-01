
from app.technical_analysis_agent import TechnicalAnalysisAgent


agent = TechnicalAnalysisAgent()

result = agent.analyze_stock(
    ticker="AAPL",
    period="1y",
    interval="1d"
)

print("\n========== TECHNICAL ANALYSIS ==========")

print("Ticker:", result["ticker"])
print("Latest Price:", result["latest_price"])
print("Trend:", result["trend"])

print("\nIndicators:")
print("SMA 20:", result["sma_20"])
print("SMA 50:", result["sma_50"])
print("EMA 20:", result["ema_20"])
print("EMA 50:", result["ema_50"])
print("RSI:", result["rsi"])
print("MACD:", result["macd"])
print("MACD Signal:", result["macd_signal"])
print("MACD Histogram:", result["macd_histogram"])
print("Volatility:", result["historical_volatility"], "%")

print("\nConditions:")
for condition in result["conditions"]:
    print("-", condition)

print("\nSummary:")
for line in result["summary"]:
    print("-", line)

print("\nNumber of chart records:", len(result["chart_data"]))
