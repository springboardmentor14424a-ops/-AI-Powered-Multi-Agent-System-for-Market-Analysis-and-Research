
from app.yahoo_data_service import get_stock_data

print("=" * 60)
print("HISTORICAL STOCK PRICE RETRIEVAL")
print("=" * 60)

ticker = "AAPL"
analysis_period = "3 Months"

print("\nSelected Ticker:", ticker)
print("Selected Period:", analysis_period)

result = get_stock_data(
    ticker,
    analysis_period
)

print("\nHISTORICAL SUMMARY")

print("Ticker:", result["ticker"])
print("Period:", result["analysis_period"])
print("Start Date:", result["data_start_date"])
print("End Date:", result["data_end_date"])
print("Records:", result["records_count"])

print("\nPRICE STATISTICS")

print("Starting Price:", result["starting_price"])
print("Ending Price:", result["ending_price"])
print("Highest Price:", result["highest_price"])
print("Lowest Price:", result["lowest_price"])
print("Average Price:", result["average_price"])
print("Average Volume:", result["average_volume"])
print("Price Change:", result["price_change"])
print("Percentage Change:", result["percentage_change"])

print("\nFIRST FIVE HISTORICAL RECORDS")

for record in result["historical_data"][:5]:
    print(record)

print("\nHISTORICAL RETRIEVAL COMPLETED")
