"""
Build and execute notebooks/03_technical_analysis.ipynb
Module 4: Technical Analysis Agent
- Loads and preprocesses all 98 NIFTY stocks from archive_data/Stock_*.xlsx
- Implements all 8 Technical Analysis Agent tasks with embedded outputs & charts
"""
import os
import nbformat
from nbformat.v4 import new_notebook, new_code_cell, new_markdown_cell
from run_and_embed_notebook import execute_notebook

os.makedirs("notebooks", exist_ok=True)
notebook_path = os.path.join("notebooks", "03_technical_analysis.ipynb")

print("Building Notebook 3: Technical Analysis Agent (Module 4)...")

cells = []

# Title Markdown
cells.append(new_markdown_cell("""# Technical Analysis Agent — Historical Price & Indicator Analysis
## Module 4: Dataset Preprocessing, Technical Indicators, Visualization & Condition Evaluation

This notebook preprocesses the multi-stock historical OHLCV dataset (`archive_data/Stock_*.xlsx`) used in the ML pipeline and implements all **8 Technical Analysis Agent features**, each in its own dedicated section:

1. **Dataset Ingestion & Preprocessing**: Missing value checks/imputation, duplicate `(Symbol, Date)` removal, OHLC consistency (`High >= Low`, bounded `Open/Close`), positive price/volume verification, and chronological sorting.
2. **Historical Price Trend Analysis**: Period returns, annualized drift/CAGR, linear regression trend slope, drawdown, and range position.
3. **Simple Moving Average (SMA)**: SMA-20, SMA-50, SMA-200, price spreads, and Golden/Death Cross detection.
4. **Exponential Moving Average (EMA)**: EMA-12, EMA-20, EMA-26, EMA-50, responsiveness comparison, and EMA crossover signals.
5. **Relative Strength Index (RSI-14)**: Wilder-smoothed RSI-14, overbought (`>=70`) / oversold (`<=30`) / neutral regimes across all stocks.
6. **Moving Average Convergence Divergence (MACD 12/26/9)**: MACD Line, Signal Line, Histogram, and signal/zero-line crossovers.
7. **Historical Volatility Calculation**: Daily log-return volatility (20D & 60D annualized), ATR-14 (%), and 20-day Bollinger Bands / bandwidth.
8. **Price & Indicator Charts + Predefined Technical Conditions**: Multi-panel technical charts and rule-based evaluation explaining whether selected indicators show an **Upward Trend**, **Downward Trend**, or **Mixed Signals**.

> **Disclaimer**: *Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.*
"""))

# Cell 1: Dataset Ingestion & Preprocessing
cells.append(new_code_cell("""# Cell 1: Dataset Ingestion & Preprocessing (All 98 Equities from archive_data/)
import os
import glob
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

warnings.filterwarnings('ignore')
plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
pd.set_option('display.max_columns', 40)
pd.set_option('display.width', 140)
pd.set_option('display.float_format', lambda x: f'{x:.2f}')

data_files = sorted(glob.glob(os.path.join('..', 'archive_data', 'Stock_*.xlsx')))
if not data_files:
    data_files = sorted(glob.glob(os.path.join('archive_data', 'Stock_*.xlsx')))

print(f"Found {len(data_files)} stock Excel files in archive_data/.")

dfs = []
for f in data_files:
    tdf = pd.read_excel(f)
    if 'Symbol' not in tdf.columns:
        tdf['Symbol'] = os.path.basename(f).replace('Stock_', '').replace('.xlsx', '')
    dfs.append(tdf)

raw_df = pd.concat(dfs, ignore_index=True)
raw_rows = len(raw_df)

# Normalize column names
raw_df.columns = [c.strip() for c in raw_df.columns]
raw_df['Date'] = pd.to_datetime(raw_df['Date'], errors='coerce')

# Audit raw dataset quality before cleaning
missing_before = raw_df.isnull().sum()
invalid_dates = int(raw_df['Date'].isna().sum())
dup_count = int(raw_df.duplicated(subset=['Symbol', 'Date'], keep='first').sum())
bad_hl = int((raw_df['High'] < raw_df['Low']).sum())
bad_prices = int(((raw_df['Open'] <= 0) | (raw_df['High'] <= 0) | (raw_df['Low'] <= 0) | (raw_df['Close'] <= 0)).sum())
bad_vol = int((raw_df['Volume'] < 0).sum())

# Preprocess rigorously
df = raw_df.dropna(subset=['Date', 'Symbol', 'Close']).copy()
df = df.sort_values(['Symbol', 'Date']).drop_duplicates(subset=['Symbol', 'Date'], keep='first').reset_index(drop=True)

# Fill missing Open/High/Low if Close exists, and impute sparse metadata columns
for col in ['Open', 'High', 'Low']:
    df[col] = pd.to_numeric(df[col], errors='coerce')
df['Close'] = pd.to_numeric(df['Close'], errors='coerce')
df['Volume'] = pd.to_numeric(df['Volume'], errors='coerce').fillna(0).clip(lower=0)

df['Open'] = df['Open'].fillna(df['Close'])
df['High'] = df['High'].fillna(df[['Open', 'Close']].max(axis=1))
df['Low'] = df['Low'].fillna(df[['Open', 'Close']].min(axis=1))

if 'Trades' in df.columns:
    df['Trades'] = pd.to_numeric(df['Trades'], errors='coerce').fillna(0)
if '%Deliverble' in df.columns:
    df['%Deliverble'] = pd.to_numeric(df['%Deliverble'], errors='coerce')
    df['%Deliverble'] = df.groupby('Symbol')['%Deliverble'].transform(lambda s: s.fillna(s.median())).fillna(0.5)

# Enforce positive OHLC and consistent [Low, High] bounds
df = df[df['Close'] > 0].copy()
for col in ['Open', 'High', 'Low']:
    df[col] = df[col].where(df[col] > 0, df['Close'])

swap_mask = df['High'] < df['Low']
df.loc[swap_mask, ['High', 'Low']] = df.loc[swap_mask, ['Low', 'High']].values
df['High'] = np.maximum(df['High'], df[['Open', 'Close']].max(axis=1))
df['Low'] = np.minimum(df['Low'], df[['Open', 'Close']].min(axis=1))
df = df.sort_values(['Symbol', 'Date']).reset_index(drop=True)

print("=" * 72)
print("MODULE 4 — DATASET PREPROCESSING & QUALITY VALIDATION SUMMARY")
print("=" * 72)
print(f"Total Stock Files Loaded       : {len(data_files)}")
print(f"Unique Symbols                 : {df['Symbol'].nunique()}")
print(f"Raw Rows Ingested              : {raw_rows:,}")
print(f"Duplicate (Symbol, Date) Rows  : {dup_count:,} (removed)")
print(f"Invalid Dates                  : {invalid_dates:,}")
print(f"High < Low Inconsistencies     : {bad_hl:,}")
print(f"Non-Positive Price Entries     : {bad_prices:,}")
print(f"Negative Volume Entries        : {bad_vol:,}")
print(f"Clean Preprocessed Rows        : {len(df):,}")
print(f"Date Span                      : {df['Date'].min().strftime('%Y-%m-%d')} -> {df['Date'].max().strftime('%Y-%m-%d')}")
print("\\nMissing Columns Before Preprocessing:")
print(missing_before[missing_before > 0].to_string())
"""))

# Cell 2: Feature 1 - Historical Price Trend Analysis
cells.append(new_code_cell("""# Cell 2 [Feature 1]: Historical Price Trend Analysis
trend_rows = []
for sym, grp in df.groupby('Symbol'):
    g = grp.sort_values('Date').tail(252).reset_index(drop=True)  # Trailing 1Y (~252 sessions)
    if len(g) < 30:
        continue
    start_p = float(g['Close'].iloc[0])
    end_p = float(g['Close'].iloc[-1])
    total_ret = ((end_p - start_p) / start_p) * 100.0
    years = max((g['Date'].iloc[-1] - g['Date'].iloc[0]).days / 365.25, 1 / 252)
    cagr = ((end_p / start_p) ** (1.0 / years) - 1.0) * 100.0

    roll_max = g['Close'].cummax()
    max_dd = float(((g['Close'] - roll_max) / roll_max * 100.0).min())

    hi = float(g['High'].max())
    lo = float(g['Low'].min())
    range_pos = ((end_p - lo) / (hi - lo) * 100.0) if hi > lo else 50.0

    # Linear regression slope on log price (annualized % drift)
    x = np.arange(len(g), dtype=float)
    y = np.log(g['Close'].values)
    slope = float(np.polyfit(x, y, 1)[0])
    ann_slope_pct = (np.exp(slope * 252) - 1.0) * 100.0

    if total_ret >= 8.0 and ann_slope_pct >= 5.0:
        regime = 'Upward Trend'
    elif total_ret <= -8.0 and ann_slope_pct <= -5.0:
        regime = 'Downward Trend'
    else:
        regime = 'Sideways / Mixed'

    trend_rows.append({
        'Symbol': sym,
        'Sessions': len(g),
        'Start_Close': round(start_p, 2),
        'Latest_Close': round(end_p, 2),
        'Return_1Y_Pct': round(total_ret, 2),
        'Ann_Slope_Pct': round(ann_slope_pct, 2),
        'Max_Drawdown_Pct': round(max_dd, 2),
        'Range_Pos_Pct': round(range_pos, 1),
        'Trend_Regime': regime,
    })

trend_df = pd.DataFrame(trend_rows)
print("Historical Price Trend Regime Counts (Trailing 252 Sessions):")
print(trend_df['Trend_Regime'].value_counts().to_string())
print("\\nTop 8 Upward Trend Performers:")
print(trend_df.sort_values('Return_1Y_Pct', ascending=False).head(8).to_string(index=False))

# Plot normalized 1Y cumulative price curves for 5 benchmark NIFTY stocks
bench_syms = ['RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'TATAMOTORS']
fig, ax = plt.subplots(figsize=(13, 5))
for sym in bench_syms:
    sub = df[df['Symbol'] == sym].sort_values('Date').tail(252)
    if not sub.empty:
        norm_price = (sub['Close'] / sub['Close'].iloc[0]) * 100.0
        ax.plot(sub['Date'], norm_price, linewidth=2, label=f"{sym} ({norm_price.iloc[-1]-100:+.1f}%)")
ax.axhline(100, color='gray', linestyle='--', linewidth=1, alpha=0.7)
ax.set_title('Feature 1: Historical Price Trend Analysis (Trailing 1Y Normalized Base = 100)', fontsize=13, fontweight='bold')
ax.set_ylabel('Normalized Price Index (Base = 100)')
ax.legend(loc='upper left')
plt.tight_layout()
plt.show()
"""))

# Cell 3: Feature 2 - Simple Moving Average (SMA)
cells.append(new_code_cell("""# Cell 3 [Feature 2]: Simple Moving Average (SMA 20, 50, 200)
df['SMA_20'] = df.groupby('Symbol')['Close'].transform(lambda s: s.rolling(20, min_periods=20).mean())
df['SMA_50'] = df.groupby('Symbol')['Close'].transform(lambda s: s.rolling(50, min_periods=50).mean())
df['SMA_200'] = df.groupby('Symbol')['Close'].transform(lambda s: s.rolling(200, min_periods=200).mean())

latest_df = df.groupby('Symbol', as_index=False).tail(1).copy()
latest_df['Pct_vs_SMA20'] = ((latest_df['Close'] - latest_df['SMA_20']) / latest_df['SMA_20'] * 100).round(2)
latest_df['Pct_vs_SMA50'] = ((latest_df['Close'] - latest_df['SMA_50']) / latest_df['SMA_50'] * 100).round(2)
latest_df['Pct_vs_SMA200'] = ((latest_df['Close'] - latest_df['SMA_200']) / latest_df['SMA_200'] * 100).round(2)
latest_df['SMA_Cross'] = np.where(
    latest_df['SMA_50'] > latest_df['SMA_200'], 'Golden Cross (50>200)', 'Death Cross (50<200)'
)

print("SMA Cross-Sectional Snapshot (Sample Benchmark Stocks):")
sample_cols = ['Symbol', 'Close', 'SMA_20', 'SMA_50', 'SMA_200', 'Pct_vs_SMA20', 'Pct_vs_SMA50', 'SMA_Cross']
print(latest_df[latest_df['Symbol'].isin(['RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'ICICIBANK', 'SBIN', 'TATAMOTORS', 'WIPRO'])][sample_cols].to_string(index=False))

fig, axes = plt.subplots(1, 2, figsize=(15, 5))
for ax, sym in zip(axes, ['RELIANCE', 'TCS']):
    sub = df[df['Symbol'] == sym].tail(300)
    ax.plot(sub['Date'], sub['Close'], label='Close', color='#111827', linewidth=1.8)
    ax.plot(sub['Date'], sub['SMA_20'], label='SMA 20', color='#10b981', linewidth=1.5)
    ax.plot(sub['Date'], sub['SMA_50'], label='SMA 50', color='#3b82f6', linewidth=1.5)
    ax.plot(sub['Date'], sub['SMA_200'], label='SMA 200', color='#f59e0b', linewidth=1.8, linestyle='--')
    ax.set_title(f'Feature 2: {sym} — Close vs SMA (20, 50, 200)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Price (INR)')
    ax.legend(loc='upper left', fontsize=9)
plt.tight_layout()
plt.show()
"""))

# Cell 4: Feature 3 - Exponential Moving Average (EMA)
cells.append(new_code_cell("""# Cell 4 [Feature 3]: Exponential Moving Average (EMA 12, 20, 26, 50)
df['EMA_12'] = df.groupby('Symbol')['Close'].transform(lambda s: s.ewm(span=12, adjust=False).mean())
df['EMA_20'] = df.groupby('Symbol')['Close'].transform(lambda s: s.ewm(span=20, adjust=False).mean())
df['EMA_26'] = df.groupby('Symbol')['Close'].transform(lambda s: s.ewm(span=26, adjust=False).mean())
df['EMA_50'] = df.groupby('Symbol')['Close'].transform(lambda s: s.ewm(span=50, adjust=False).mean())

latest_ema = df.groupby('Symbol', as_index=False).tail(1).copy()
latest_ema['EMA_Signal'] = np.where(
    (latest_ema['EMA_12'] > latest_ema['EMA_26']) & (latest_ema['Close'] > latest_ema['EMA_20']),
    'Bullish EMA Alignment',
    np.where(
        (latest_ema['EMA_12'] < latest_ema['EMA_26']) & (latest_ema['Close'] < latest_ema['EMA_20']),
        'Bearish EMA Alignment',
        'Mixed EMA Crossover'
    )
)
print("EMA Alignment Across All 98 Stocks:")
print(latest_ema['EMA_Signal'].value_counts().to_string())

fig, axes = plt.subplots(1, 2, figsize=(15, 5))
for ax, sym in zip(axes, ['INFY', 'HDFCBANK']):
    sub = df[df['Symbol'] == sym].tail(180)
    ax.plot(sub['Date'], sub['Close'], label='Close', color='#111827', linewidth=1.8)
    ax.plot(sub['Date'], sub['EMA_12'], label='EMA 12', color='#06b6d4', linewidth=1.4)
    ax.plot(sub['Date'], sub['EMA_26'], label='EMA 26', color='#ef4444', linewidth=1.4)
    ax.plot(sub['Date'], sub['EMA_50'], label='EMA 50', color='#8b5cf6', linewidth=1.5, linestyle='--')
    ax.set_title(f'Feature 3: {sym} — Exponential Moving Averages (12, 26, 50)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Price (INR)')
    ax.legend(loc='upper left', fontsize=9)
plt.tight_layout()
plt.show()
"""))

# Cell 5: Feature 4 - Relative Strength Index (RSI-14)
cells.append(new_code_cell("""# Cell 5 [Feature 4]: Relative Strength Index (Wilder-Smoothed RSI-14)
def calc_wilder_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta.clip(upper=0.0))
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss != 0, 100.0)
    rsi = rsi.where((avg_gain != 0) | (avg_loss != 0), 50.0)
    return rsi

df['RSI_14'] = df.groupby('Symbol')['Close'].transform(calc_wilder_rsi)
latest_rsi = df.groupby('Symbol', as_index=False).tail(1).copy()

def classify_rsi(val):
    if val >= 70: return 'Overbought (>=70)'
    if val >= 55: return 'Bullish Momentum (55-70)'
    if val >= 45: return 'Neutral (45-55)'
    if val >= 30: return 'Weak / Bearish (30-45)'
    return 'Oversold (<=30)'

latest_rsi['RSI_Zone'] = latest_rsi['RSI_14'].apply(classify_rsi)
print("Latest RSI-14 Regime Distribution (All 98 Stocks):")
print(latest_rsi['RSI_Zone'].value_counts().to_string())
print("\\nTop 5 Highest RSI Stocks:")
print(latest_rsi.sort_values('RSI_14', ascending=False).head(5)[['Symbol', 'Close', 'RSI_14', 'RSI_Zone']].to_string(index=False))
print("\\nTop 5 Lowest RSI Stocks:")
print(latest_rsi.sort_values('RSI_14', ascending=True).head(5)[['Symbol', 'Close', 'RSI_14', 'RSI_Zone']].to_string(index=False))

fig, ax = plt.subplots(figsize=(14, 4.5))
sub_rsi = df[df['Symbol'] == 'RELIANCE'].tail(252)
ax.plot(sub_rsi['Date'], sub_rsi['RSI_14'], color='#8b5cf6', linewidth=1.8, label='RELIANCE RSI (14)')
ax.axhline(70, color='#ef4444', linestyle='--', linewidth=1.2, label='Overbought (70)')
ax.axhline(50, color='#6b7280', linestyle=':', linewidth=1.0, label='Midline (50)')
ax.axhline(30, color='#10b981', linestyle='--', linewidth=1.2, label='Oversold (30)')
ax.fill_between(sub_rsi['Date'], 70, 100, color='#ef4444', alpha=0.08)
ax.fill_between(sub_rsi['Date'], 0, 30, color='#10b981', alpha=0.08)
ax.set_ylim(0, 100)
ax.set_title('Feature 4: RELIANCE Relative Strength Index (RSI-14) Over Trailing 1Y', fontsize=12, fontweight='bold')
ax.set_ylabel('RSI (0 - 100)')
ax.legend(loc='upper left', ncol=4, fontsize=9)
plt.tight_layout()
plt.show()
"""))

# Cell 6: Feature 5 - MACD (12, 26, 9)
cells.append(new_code_cell("""# Cell 6 [Feature 5]: Moving Average Convergence Divergence (MACD 12, 26, 9)
df['MACD'] = df['EMA_12'] - df['EMA_26']
df['MACD_Signal'] = df.groupby('Symbol')['MACD'].transform(lambda s: s.ewm(span=9, adjust=False).mean())
df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']

latest_macd = df.groupby('Symbol', as_index=False).tail(1).copy()
latest_macd['MACD_State'] = np.where(
    (latest_macd['MACD'] > latest_macd['MACD_Signal']) & (latest_macd['MACD'] > 0),
    'Bullish Above Zero',
    np.where(
        latest_macd['MACD'] > latest_macd['MACD_Signal'],
        'Bullish Crossover (<0)',
        np.where(
            latest_macd['MACD'] < 0,
            'Bearish Below Zero',
            'Bearish Pullback (>0)'
        )
    )
)
print("Latest MACD (12, 26, 9) State Distribution (All 98 Stocks):")
print(latest_macd['MACD_State'].value_counts().to_string())

fig, ax = plt.subplots(figsize=(14, 4.5))
sub_m = df[df['Symbol'] == 'TCS'].tail(252)
colors = ['#10b981' if v >= 0 else '#ef4444' for v in sub_m['MACD_Hist']]
ax.bar(sub_m['Date'], sub_m['MACD_Hist'], color=colors, alpha=0.55, label='MACD Histogram')
ax.plot(sub_m['Date'], sub_m['MACD'], color='#3b82f6', linewidth=1.7, label='MACD Line (12-26)')
ax.plot(sub_m['Date'], sub_m['MACD_Signal'], color='#f59e0b', linewidth=1.5, label='Signal Line (9)')
ax.axhline(0, color='#6b7280', linestyle='--', linewidth=1.0)
ax.set_title('Feature 5: TCS MACD (12, 26, 9) Line, Signal & Histogram', fontsize=12, fontweight='bold')
ax.set_ylabel('MACD Value')
ax.legend(loc='upper left', ncol=4, fontsize=9)
plt.tight_layout()
plt.show()
"""))

# Cell 7: Feature 6 - Historical Volatility Calculation
cells.append(new_code_cell("""# Cell 7 [Feature 6]: Historical Volatility Calculation (20D/60D Annualized, ATR-14, Bollinger Bands)
df['Daily_Return'] = df.groupby('Symbol')['Close'].pct_change()
df['Log_Return'] = np.log(df['Close'] / df.groupby('Symbol')['Close'].shift(1))
df['Vol_20D_Ann_Pct'] = df.groupby('Symbol')['Log_Return'].transform(lambda s: s.rolling(20).std() * np.sqrt(252) * 100.0)
df['Vol_60D_Ann_Pct'] = df.groupby('Symbol')['Log_Return'].transform(lambda s: s.rolling(60).std() * np.sqrt(252) * 100.0)

# Average True Range (ATR-14)
prev_close = df.groupby('Symbol')['Close'].shift(1)
tr1 = df['High'] - df['Low']
tr2 = (df['High'] - prev_close).abs()
tr3 = (df['Low'] - prev_close).abs()
df['True_Range'] = np.maximum(tr1, np.maximum(tr2, tr3))
df['ATR_14'] = df.groupby('Symbol')['True_Range'].transform(lambda s: s.rolling(14).mean())
df['ATR_Pct'] = (df['ATR_14'] / df['Close']) * 100.0

# 20-Day Bollinger Bands
std_20 = df.groupby('Symbol')['Close'].transform(lambda s: s.rolling(20).std())
df['BB_Upper'] = df['SMA_20'] + 2.0 * std_20
df['BB_Lower'] = df['SMA_20'] - 2.0 * std_20
df['BB_Bandwidth_Pct'] = ((df['BB_Upper'] - df['BB_Lower']) / df['SMA_20']) * 100.0

latest_vol = df.groupby('Symbol', as_index=False).tail(1).copy()
latest_vol['Vol_Regime'] = np.where(
    latest_vol['Vol_20D_Ann_Pct'] < 20.0, 'Low (<20% Ann.)',
    np.where(latest_vol['Vol_20D_Ann_Pct'] <= 35.0, 'Moderate (20-35% Ann.)', 'High (>35% Ann.)')
)
print("Historical Volatility Summary (Sample Stocks):")
print(latest_vol[latest_vol['Symbol'].isin(['RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'TATAMOTORS', 'ITC', 'HINDUNILVR'])][
    ['Symbol', 'Vol_20D_Ann_Pct', 'Vol_60D_Ann_Pct', 'ATR_Pct', 'BB_Bandwidth_Pct', 'Vol_Regime']
].to_string(index=False))

fig, axes = plt.subplots(1, 2, figsize=(15, 4.5))
sub_v = df[df['Symbol'] == 'RELIANCE'].tail(252)
axes[0].plot(sub_v['Date'], sub_v['Vol_20D_Ann_Pct'], color='#ef4444', linewidth=1.6, label='20D Annualized Vol (%)')
axes[0].plot(sub_v['Date'], sub_v['Vol_60D_Ann_Pct'], color='#3b82f6', linewidth=1.6, linestyle='--', label='60D Annualized Vol (%)')
axes[0].set_title('Feature 6a: RELIANCE Rolling Historical Volatility (20D vs 60D)', fontsize=11, fontweight='bold')
axes[0].set_ylabel('Annualized Volatility (%)')
axes[0].legend()

sns.histplot(latest_vol['Vol_20D_Ann_Pct'].dropna(), bins=20, kde=True, color='#10b981', ax=axes[1])
axes[1].axvline(20, color='#3b82f6', linestyle='--', label='20% Low/Moderate Cutoff')
axes[1].axvline(35, color='#ef4444', linestyle='--', label='35% High Vol Cutoff')
axes[1].set_title('Feature 6b: 20D Volatility Distribution Across 98 Stocks', fontsize=11, fontweight='bold')
axes[1].set_xlabel('Annualized Volatility (%)')
axes[1].legend()
plt.tight_layout()
plt.show()
"""))

# Cell 8: Feature 7 - Integrated Price & Indicator Charts
cells.append(new_code_cell("""# Cell 8 [Feature 7]: Multi-Panel Price & Technical Indicator Chart Dashboard
def plot_technical_dashboard(symbol, lookback=220):
    sub = df[df['Symbol'] == symbol].tail(lookback).copy()
    fig, axes = plt.subplots(4, 1, figsize=(15, 13), sharex=True, gridspec_kw={'height_ratios': [3, 1.1, 1.2, 1.1]})
    fig.suptitle(f'Feature 7: Technical Analysis Dashboard — {symbol} (Last {len(sub)} Sessions)', fontsize=14, fontweight='bold')

    # Panel 1: Price + SMA + EMA + Bollinger Bands
    ax1 = axes[0]
    ax1.fill_between(sub['Date'], sub['BB_Lower'], sub['BB_Upper'], color='#94a3b8', alpha=0.18, label='Bollinger Bands (20, 2)')
    ax1.plot(sub['Date'], sub['Close'], color='#0f172a', linewidth=2.0, label='Close Price')
    ax1.plot(sub['Date'], sub['SMA_20'], color='#10b981', linewidth=1.3, label='SMA 20')
    ax1.plot(sub['Date'], sub['SMA_50'], color='#3b82f6', linewidth=1.4, label='SMA 50')
    ax1.plot(sub['Date'], sub['SMA_200'], color='#f59e0b', linewidth=1.6, linestyle='--', label='SMA 200')
    ax1.plot(sub['Date'], sub['EMA_12'], color='#06b6d4', linewidth=1.1, alpha=0.85, label='EMA 12')
    ax1.set_ylabel('Price (INR)')
    ax1.legend(loc='upper left', ncol=6, fontsize=8.5)

    # Panel 2: RSI (14)
    ax2 = axes[1]
    ax2.plot(sub['Date'], sub['RSI_14'], color='#8b5cf6', linewidth=1.6, label='RSI (14)')
    ax2.axhline(70, color='#ef4444', linestyle='--', linewidth=1)
    ax2.axhline(30, color='#10b981', linestyle='--', linewidth=1)
    ax2.fill_between(sub['Date'], 70, 100, color='#ef4444', alpha=0.07)
    ax2.fill_between(sub['Date'], 0, 30, color='#10b981', alpha=0.07)
    ax2.set_ylim(0, 100)
    ax2.set_ylabel('RSI (14)')
    ax2.legend(loc='upper left', fontsize=8.5)

    # Panel 3: MACD (12, 26, 9)
    ax3 = axes[2]
    hist_cols = ['#10b981' if v >= 0 else '#ef4444' for v in sub['MACD_Hist']]
    ax3.bar(sub['Date'], sub['MACD_Hist'], color=hist_cols, alpha=0.55, label='Histogram')
    ax3.plot(sub['Date'], sub['MACD'], color='#2563eb', linewidth=1.5, label='MACD')
    ax3.plot(sub['Date'], sub['MACD_Signal'], color='#f97316', linewidth=1.4, label='Signal')
    ax3.axhline(0, color='#6b7280', linestyle=':', linewidth=1)
    ax3.set_ylabel('MACD')
    ax3.legend(loc='upper left', ncol=3, fontsize=8.5)

    # Panel 4: 20D Historical Volatility
    ax4 = axes[3]
    ax4.plot(sub['Date'], sub['Vol_20D_Ann_Pct'], color='#dc2626', linewidth=1.5, label='20D Ann. Volatility (%)')
    ax4.plot(sub['Date'], sub['Vol_60D_Ann_Pct'], color='#475569', linewidth=1.2, linestyle='--', label='60D Ann. Volatility (%)')
    ax4.set_ylabel('Vol (%)')
    ax4.set_xlabel('Date')
    ax4.legend(loc='upper left', ncol=2, fontsize=8.5)

    plt.tight_layout()
    plt.show()

plot_technical_dashboard('RELIANCE')
"""))

# Cell 9: Feature 8 - Predefined Technical Conditions & Explanatory Verdict
cells.append(new_code_cell("""# Cell 9 [Feature 8]: Identification of Predefined Technical Conditions & Agent Explanation
def evaluate_stock_technical_conditions(sub_df):
    sub = sub_df.sort_values('Date').copy()
    row = sub.iloc[-1]
    prev = sub.iloc[-2] if len(sub) > 1 else row

    conditions = []
    bull_score, bear_score = 0, 0

    # 1. SMA Trend Condition
    if pd.notna(row['SMA_20']) and pd.notna(row['SMA_50']):
        if row['Close'] > row['SMA_20'] and row['SMA_20'] > row['SMA_50']:
            status = 'Bullish'
            detail = f"Close ({row['Close']:.2f}) > SMA-20 ({row['SMA_20']:.2f}) > SMA-50 ({row['SMA_50']:.2f})"
            bull_score += 1
        elif row['Close'] < row['SMA_20'] and row['SMA_20'] < row['SMA_50']:
            status = 'Bearish'
            detail = f"Close ({row['Close']:.2f}) < SMA-20 ({row['SMA_20']:.2f}) < SMA-50 ({row['SMA_50']:.2f})"
            bear_score += 1
        else:
            status = 'Mixed'
            detail = f"Price ({row['Close']:.2f}) sits between SMA-20 ({row['SMA_20']:.2f}) & SMA-50 ({row['SMA_50']:.2f})"
        conditions.append(('SMA Trend Alignment (20/50)', status, detail))

    # 2. Long-Term Golden/Death Cross (SMA 50 vs 200)
    if pd.notna(row['SMA_50']) and pd.notna(row['SMA_200']):
        if row['SMA_50'] > row['SMA_200']:
            status = 'Bullish'
            detail = f"Golden Cross active: SMA-50 ({row['SMA_50']:.2f}) > SMA-200 ({row['SMA_200']:.2f})"
            bull_score += 1
        else:
            status = 'Bearish'
            detail = f"Death Cross active: SMA-50 ({row['SMA_50']:.2f}) < SMA-200 ({row['SMA_200']:.2f})"
            bear_score += 1
        conditions.append(('Golden / Death Cross (50/200)', status, detail))

    # 3. EMA Trend Condition (12 vs 26)
    if row['EMA_12'] > row['EMA_26'] and row['Close'] > row['EMA_20']:
        status = 'Bullish'
        detail = f"EMA-12 ({row['EMA_12']:.2f}) > EMA-26 ({row['EMA_26']:.2f}) with price above EMA-20"
        bull_score += 1
    elif row['EMA_12'] < row['EMA_26'] and row['Close'] < row['EMA_20']:
        status = 'Bearish'
        detail = f"EMA-12 ({row['EMA_12']:.2f}) < EMA-26 ({row['EMA_26']:.2f}) with price below EMA-20"
        bear_score += 1
    else:
        status = 'Mixed'
        detail = f"EMA-12 ({row['EMA_12']:.2f}) vs EMA-26 ({row['EMA_26']:.2f}) shows transitional positioning"
    conditions.append(('EMA Crossover Trend (12/26)', status, detail))

    # 4. RSI-14 Condition
    rsi = float(row['RSI_14']) if pd.notna(row['RSI_14']) else 50.0
    if rsi >= 70:
        status = 'Overbought'
        detail = f"RSI-14 at {rsi:.1f} (>=70 Overbought zone)"
        bull_score += 1
    elif rsi >= 55:
        status = 'Bullish'
        detail = f"RSI-14 at {rsi:.1f} (Bullish momentum zone 55-70)"
        bull_score += 1
    elif rsi <= 30:
        status = 'Oversold'
        detail = f"RSI-14 at {rsi:.1f} (<=30 Oversold zone)"
        bear_score += 1
    elif rsi <= 45:
        status = 'Bearish'
        detail = f"RSI-14 at {rsi:.1f} (Weak momentum zone 30-45)"
        bear_score += 1
    else:
        status = 'Neutral'
        detail = f"RSI-14 at {rsi:.1f} (Neutral consolidation 45-55)"
    conditions.append(('RSI Momentum Zone (14)', status, detail))

    # 5. MACD Condition
    if row['MACD'] > row['MACD_Signal'] and row['MACD_Hist'] > 0:
        status = 'Bullish'
        detail = f"MACD ({row['MACD']:.2f}) > Signal ({row['MACD_Signal']:.2f}), positive histogram"
        bull_score += 1
    elif row['MACD'] < row['MACD_Signal'] and row['MACD_Hist'] < 0:
        status = 'Bearish'
        detail = f"MACD ({row['MACD']:.2f}) < Signal ({row['MACD_Signal']:.2f}), negative histogram"
        bear_score += 1
    else:
        status = 'Mixed'
        detail = f"MACD ({row['MACD']:.2f}) near Signal ({row['MACD_Signal']:.2f})"
    conditions.append(('MACD Signal & Histogram', status, detail))

    # Overall Verdict: Upward Trend / Downward Trend / Mixed Signals
    if bull_score >= 4 and bear_score <= 1:
        verdict = 'Upward Trend'
    elif bear_score >= 4 and bull_score <= 1:
        verdict = 'Downward Trend'
    elif bull_score >= 3 and bear_score == 0:
        verdict = 'Upward Trend'
    elif bear_score >= 3 and bull_score == 0:
        verdict = 'Downward Trend'
    else:
        verdict = 'Mixed Signals'

    return verdict, bull_score, bear_score, conditions, row

summary_records = []
for sym, grp in df.groupby('Symbol'):
    verdict, b_sc, r_sc, conds, latest_row = evaluate_stock_technical_conditions(grp)
    summary_records.append({
        'Symbol': sym,
        'Date': latest_row['Date'].strftime('%Y-%m-%d'),
        'Close': round(float(latest_row['Close']), 2),
        'RSI_14': round(float(latest_row['RSI_14']), 1),
        'Vol_20D_Pct': round(float(latest_row['Vol_20D_Ann_Pct']), 1),
        'Bullish_Signals': b_sc,
        'Bearish_Signals': r_sc,
        'Overall_Trend': verdict,
    })

cond_summary_df = pd.DataFrame(summary_records)
print("Overall Predefined Technical Conditions Across All 98 Equities:")
print(cond_summary_df['Overall_Trend'].value_counts().to_string())

for demo_sym in ['RELIANCE', 'TCS', 'TATAMOTORS']:
    verdict, b_sc, r_sc, conds, lr = evaluate_stock_technical_conditions(df[df['Symbol'] == demo_sym])
    print(f"\\n{'='*76}")
    print(f"TECHNICAL ANALYSIS AGENT REPORT — {demo_sym} (As of {lr['Date'].strftime('%Y-%m-%d')})")
    print(f"Overall Signal Classification: {verdict} (Bullish={b_sc}, Bearish={r_sc})")
    print(f"20D Annualized Volatility: {lr['Vol_20D_Ann_Pct']:.2f}% | Close: INR {lr['Close']:.2f}")
    print("-" * 76)
    for cname, cstat, cdet in conds:
        print(f"  • [{cstat:<10}] {cname}: {cdet}")
    print("Note: Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.")

fig, ax = plt.subplots(figsize=(8, 4.5))
counts = cond_summary_df['Overall_Trend'].value_counts()
palette = {'Upward Trend': '#10b981', 'Mixed Signals': '#f59e0b', 'Downward Trend': '#ef4444'}
bars = ax.bar(counts.index, counts.values, color=[palette.get(k, '#6b7280') for k in counts.index], width=0.5)
for b in bars:
    h = b.get_height()
    ax.text(b.get_x() + b.get_width()/2, h + 0.8, f'{int(h)}', ha='center', fontweight='bold')
ax.set_title('Feature 8: Market-Wide Technical Signal Classification (98 NIFTY Stocks)', fontsize=12, fontweight='bold')
ax.set_ylabel('Number of Stocks')
plt.tight_layout()
plt.show()
"""))

nb = new_notebook()
nb.metadata = {
    "kernelspec": {
        "display_name": "Python 3 (venv)",
        "language": "python",
        "name": "python3",
    },
    "language_info": {"name": "python", "version": "3.11.0"},
}
nb.cells = cells

with open(notebook_path, "w", encoding="utf-8") as f:
    nbformat.write(nb, f)

print(f"Generated {notebook_path} with {len(cells)} cells. Executing and embedding outputs...")
execute_notebook(notebook_path, cwd="notebooks")
