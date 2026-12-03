"""Download ~5 years of daily OHLCV from Yahoo Finance for US and Indian stocks.
Run once from backend/:   python ml\\collect_prices.py
The CSV is saved in ml/data so every notebook run uses identical (static) data.
"""
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

US = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "JNJ", "WMT", "PG",
    "XOM", "KO", "PEP", "DIS", "NFLX", "INTC", "CSCO", "ORCL", "ADBE", "CRM",
    "NKE", "MCD", "HD", "BA", "CAT", "IBM", "GE", "AMD", "QCOM", "COST",
]
INDIA = [
    "TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS", "RELIANCE.NS",
    "ITC.NS", "HINDUNILVR.NS", "LT.NS", "MARUTI.NS", "TATASTEEL.NS", "SUNPHARMA.NS",
    "ONGC.NS", "NTPC.NS", "POWERGRID.NS", "COALINDIA.NS", "ASIANPAINT.NS",
    "NESTLEIND.NS", "TITAN.NS", "ULTRACEMCO.NS", "BHARTIARTL.NS", "DRREDDY.NS",
    "CIPLA.NS", "HEROMOTOCO.NS", "BRITANNIA.NS", "GRASIM.NS", "M&M.NS",
    "BAJAJ-AUTO.NS", "EICHERMOT.NS", "DIVISLAB.NS",
]


def pull(symbol):
    df = yf.Ticker(symbol).history(period="5y", auto_adjust=False)
    if df is None or df.empty:
        return None
    df = df.reset_index()
    df["date"] = pd.to_datetime(df[df.columns[0]]).dt.strftime("%Y-%m-%d")
    out = df[["date", "Open", "High", "Low", "Close", "Volume"]].copy()
    out.columns = ["date", "open", "high", "low", "close", "volume"]
    out.insert(0, "ticker", symbol)
    out.insert(1, "market", "India" if symbol.endswith(".NS") else "US")
    return out


def main():
    frames, failed = [], []
    for symbol in US + INDIA:
        try:
            df = pull(symbol)
            if df is None:
                failed.append(symbol)
            else:
                frames.append(df)
                print(f"OK     {symbol}: {len(df)} days")
        except Exception as exc:
            failed.append(symbol)
            print(f"FAILED {symbol}: {exc}")
        time.sleep(1)  # stay under Yahoo's rate limit

    data = pd.concat(frames, ignore_index=True)
    path = Path(__file__).parent / "data" / "yahoo_prices.csv"
    path.parent.mkdir(exist_ok=True)
    data.to_csv(path, index=False)
    print(f"\nSaved {len(data)} rows for {data['ticker'].nunique()} companies to {path}")
    if failed:
        print("No data for:", ", ".join(failed))


if __name__ == "__main__":
    main()
