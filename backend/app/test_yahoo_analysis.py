
from app.yahoo_data_service import (
    get_stock_data,
    get_stock_list
)

print("=" * 55)
print("STOCK RESEARCH ANALYST")
print("HISTORICAL STOCK PRICE COLLECTION")
print("=" * 55)

# Step 1: Display available companies
companies = get_stock_list()

print("\nSTEP 1: AVAILABLE COMPANIES")
print("Total companies:", len(companies))

print("\nFirst 5 companies:")
for company in companies[:5]:
    print(company)

# Step 2: Select stock
ticker = "AAPL"

print("\nSTEP 2: SELECTED STOCK")
print("Company: Apple Inc.")
print("Ticker:", ticker)

# Step 3: Select analysis period
analysis_period = "3 Months"

print("\nSTEP 3: SELECTED ANALYSIS PERIOD")
print("Period:", analysis_period)

# Step 4: Retrieve historical data
print("\nSTEP 4: RETRIEVING HISTORICAL STOCK PRICES")

result = get_stock_data(
    ticker=ticker,
    analysis_period=analysis_period
)

# Step 5: Display stock analysis
print("\nSTEP 5: STOCK ANALYSIS SUMMARY")

for key, value in result.items():
    if key != "historical_data":
        print(f"{key}: {value}")

# Step 6: Display sample historical records
print("\nSTEP 6: SAMPLE HISTORICAL RECORDS")

for record in result["historical_data"][:5]:
    print(record)

# Step 7: Display last historical record
print("\nLAST HISTORICAL RECORD")
print(result["historical_data"][-1])

print("\n" + "=" * 55)
print("HISTORICAL STOCK DATA COLLECTION COMPLETED")
print("=" * 55)
