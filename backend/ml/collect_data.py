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

INCOME = {
    "Total Revenue": "revenue",
    "Gross Profit": "gross_profit",
    "Operating Income": "operating_income",
    "Net Income": "net_income",
}
BALANCE = {
    "Total Assets": "total_assets",
    "Total Debt": "total_debt",
    "Stockholders Equity": "equity",
}


def pull(symbol):
    t = yf.Ticker(symbol)
    inc = t.income_stmt
    bal = t.balance_sheet
    if inc is None or inc.empty:
        return None

    out = pd.DataFrame(index=inc.columns)
    for label, name in INCOME.items():
        out[name] = inc.loc[label] if label in inc.index else float("nan")
    for label, name in BALANCE.items():
        if bal is not None and not bal.empty and label in bal.index:
            out[name] = bal.loc[label].reindex(out.index)
        else:
            out[name] = float("nan")

    out.index.name = "fiscal_year_end"
    out = out.reset_index()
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
                print(f"OK     {symbol}: {len(df)} years")
        except Exception as exc:
            failed.append(symbol)
            print(f"FAILED {symbol}: {exc}")
        time.sleep(1)

    data = pd.concat(frames, ignore_index=True)
    path = Path(__file__).parent / "data" / "raw_financials.csv"
    data.to_csv(path, index=False)
    print(f"\nSaved {len(data)} rows for {data['ticker'].nunique()} companies to {path}")
    if failed:
        print("No data for:", ", ".join(failed))


if __name__ == "__main__":
    main()