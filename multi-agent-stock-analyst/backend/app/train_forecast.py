"""
app/ml/train_forecast.py
Trains 7 direct XGBoost models (one per horizon h = 1..7).
Target = percentage return: close[t+h] / close[t] - 1  (comparable across stocks).

Run from the backend folder:
    python -m app.ml.train_forecast path/to/cleaned_data.csv
"""
import sys, json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error

from app.features import build_features, FEATURE_COLS, HORIZON

DATA_PATH = sys.argv[1] if len(sys.argv) > 1 else "data/cleaned_stock_data.csv"
TICKER_COL = "ticker"          # check: data[TICKER_COL].nunique() should be your number of stocks
MODEL_DIR = Path(__file__).parent / "models"
MODEL_DIR.mkdir(exist_ok=True)

# ---------- 1. load ----------
data = pd.read_csv(DATA_PATH)
data.columns = data.columns.str.strip().str.lower()
data["date"] = pd.to_datetime(data["date"])
if "series" in data.columns:           # NSE data: keep normal equity rows only
    data = data[data["series"].astype(str).str.strip() == "EQ"]

# ---------- 2. features + targets, per stock ----------
target_cols = [f"target_{h}" for h in range(1, HORIZON + 1)]
frames = []
for _, g in data.groupby(TICKER_COL):
    f = build_features(g)
    for h in range(1, HORIZON + 1):
        f[f"target_{h}"] = f["close"].shift(-h) / f["close"] - 1   # shift within ONE stock only
    frames.append(f)

df = pd.concat(frames, ignore_index=True).dropna(subset=FEATURE_COLS + target_cols)
# unadjusted splits/bonus issues create fake +-50% jumps -> drop them
df = df[df[target_cols].abs().max(axis=1) < 0.5]
print(f"Rows: {len(df):,} | Stocks: {data[TICKER_COL].nunique()} | "
      f"{df['date'].min().date()} -> {df['date'].max().date()}")

# ---------- 3. time-based split (no shuffling) ----------
dates = np.sort(df["date"].unique())
cutoff = pd.Timestamp(dates[int(len(dates) * 0.8)])
train = df[df["date"] < cutoff - pd.Timedelta(days=10)]   # gap so targets don't leak into test
test = df[df["date"] >= cutoff]
print(f"Train: {len(train):,} rows | Test: {len(test):,} rows (from {cutoff.date()})\n")

params = dict(n_estimators=300, learning_rate=0.03, max_depth=4,
              subsample=0.8, colsample_bytree=0.8, min_child_weight=5,
              random_state=42, n_jobs=-1)

# ---------- 4. one model per horizon ----------
print(f"{'h':>2} | {'MAE model':>9} | {'MAE zero-baseline':>17} | {'direction acc':>13}")
for h in range(1, HORIZON + 1):
    t = f"target_{h}"
    model = xgb.XGBRegressor(**params).fit(train[FEATURE_COLS], train[t])
    pred = model.predict(test[FEATURE_COLS])
    mae = mean_absolute_error(test[t], pred)
    base = mean_absolute_error(test[t], np.zeros(len(test)))   # "price won't change"
    acc = (np.sign(pred) == np.sign(test[t])).mean()
    print(f"{h:>2} | {mae:9.4f} | {base:17.4f} | {acc:13.1%}")

    # refit on ALL data for the version used in production
    final = xgb.XGBRegressor(**params).fit(df[FEATURE_COLS], df[t])
    final.save_model(str(MODEL_DIR / f"xgb_h{h}.json"))

(MODEL_DIR / "meta.json").write_text(
    json.dumps({"horizon": HORIZON, "feature_cols": FEATURE_COLS}))
print(f"\nSaved {HORIZON} models to {MODEL_DIR}")