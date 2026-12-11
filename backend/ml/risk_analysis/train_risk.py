import os, json, joblib
import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score

os.makedirs("backend/ml/risk_analysis/models", exist_ok=True)

tickers = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "LT.NS",
    "SUNPHARMA.NS", "NESTLEIND.NS", "ASIANPAINT.NS", "ADANIENT.NS",
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "JPM", "JNJ", "PG", "KO", "AMD"
]

print("Downloading 5y historical prices for Risk Analysis dataset...")
all_symbols = tickers + ["^NSEI", "^GSPC"]
raw = yf.download(all_symbols, period="5y", group_by="ticker", auto_adjust=True, progress=False)

nifty_ret = raw["^NSEI"]["Close"].pct_change().dropna()
sp500_ret = raw["^GSPC"]["Close"].pct_change().dropna()

rows = []
for tk in tickers:
    sub = raw[tk]["Close"].dropna()
    if len(sub) < 300:
        continue
    ret = sub.pct_change().dropna()
    bench = nifty_ret if tk.endswith(".NS") else sp500_ret

    # Sample rolling 252-day (1-year) risk windows every 25 trading days
    for end_idx in range(252, len(ret), 25):
        win_ret = ret.iloc[end_idx - 252:end_idx]
        win_price = sub.iloc[end_idx - 252:end_idx]
        aligned = pd.concat([win_ret, bench], axis=1, join="inner").dropna()
        if len(aligned) < 180:
            continue

        ann_vol = float(win_ret.std() * np.sqrt(252))
        cov = np.cov(aligned.iloc[:, 0], aligned.iloc[:, 1])
        beta = float(cov[0, 1] / cov[1, 1]) if cov[1, 1] > 0 else 1.0
        cum_max = win_price.cummax()
        max_dd = float(((win_price - cum_max) / cum_max).min())
        var_95 = float(np.percentile(win_ret, 5))
        cvar_95 = float(win_ret[win_ret <= var_95].mean())
        ann_ret = float(win_ret.mean() * 252)
        sharpe = float((ann_ret - 0.05) / ann_vol) if ann_vol > 0 else 0.0
        downside = win_ret[win_ret < 0]
        down_std = float(downside.std() * np.sqrt(252)) if len(downside) > 5 else ann_vol
        sortino = float((ann_ret - 0.05) / down_std) if down_std > 0 else 0.0

        rows.append({
            "ticker": tk, "ann_vol": ann_vol, "beta": beta, "max_dd": max_dd,
            "var_95": var_95, "cvar_95": cvar_95, "sharpe": sharpe, "sortino": sortino,
        })
df = pd.DataFrame(rows)

def label_risk(r):
    if r["ann_vol"] >= 0.36 or r["max_dd"] <= -0.28 or r["beta"] >= 1.35:
        return "High Risk (Aggressive)"
    elif r["ann_vol"] <= 0.22 and r["max_dd"] >= -0.15 and r["beta"] <= 1.05:
        return "Low Risk (Defensive)"
    return "Moderate Risk (Balanced)"

df["risk_regime"] = df.apply(label_risk, axis=1)
df.to_csv("backend/ml/risk_analysis/models/yfinance_risk_snapshot.csv", index=False)
print("Risk snapshot saved! Rows:", len(df))
print(df["risk_regime"].value_counts())

feature_cols = ["ann_vol", "beta", "max_dd", "var_95", "cvar_95", "sharpe", "sortino"]
X_train, X_test, y_train, y_test = train_test_split(df[feature_cols], df["risk_regime"], test_size=0.20, random_state=42, stratify=df["risk_regime"])

models = {
    "Gaussian Naive Bayes": make_pipeline(StandardScaler(), GaussianNB()),
    "KNN (k=5, weighted)": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=5, weights="distance")),
    "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(C=5.0, max_iter=1000)),
    "SVM (RBF Kernel)": make_pipeline(StandardScaler(), SVC(C=5.0, kernel="rbf", probability=True, random_state=42)),
    "Random Forest": RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42),
}

results, trained = {}, {}
for name, clf in models.items():
    clf.fit(X_train, y_train)
    acc = round(accuracy_score(y_test, clf.predict(X_test)) * 100, 2)
    results[name] = acc
    trained[name] = clf
    print(f"Risk Classifier — {name}: {acc}%")

best_name = max(results, key=results.get)
joblib.dump(trained[best_name], "backend/ml/risk_analysis/models/risk_agent_model.joblib")
print(f"Saved winning model: {best_name} ({results[best_name]}%)")
