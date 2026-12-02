import yfinance as yf


def search_stock(query: str):
    search_results = yf.Search(query)

    stocks = []

    for item in search_results.quotes:
        if item.get("quoteType") == "EQUITY":
            stocks.append({
                "symbol": item.get("symbol"),
                "name": item.get("longname") or item.get("shortname"),
                "exchange": item.get("exchange"),
                "type": item.get("quoteType")
            })

    return stocks


def get_stock_price(symbol: str):
    stock = yf.Ticker(symbol)
    data = stock.history(period="1d")

    if data.empty:
        return None

    latest = data.iloc[-1]

    return {
        "symbol": symbol.upper(),
        "price": round(float(latest["Close"]), 2),
        "currency": stock.fast_info.get("currency", "Unknown")
    }


def get_historical_data(symbol: str, period: str = "1mo"):
    stock = yf.Ticker(symbol)
    data = stock.history(period=period)

    if data.empty:
        return []

    records = []

    for date, row in data.iterrows():
        records.append({
            "date": date.strftime("%Y-%m-%d"),
            "open": round(float(row["Open"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "close": round(float(row["Close"]), 2),
            "volume": int(row["Volume"])
        })

    return records