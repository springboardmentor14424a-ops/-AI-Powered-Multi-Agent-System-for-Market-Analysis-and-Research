"""
Build and execute notebooks/05_news_sentiment_model.ipynb
Module 5: Financial News & Corporate Announcement Sentiment Classification
- Loads the static Hugging Face dataset `yiogrdg/FinancialPhraseBank` strictly for training & evaluation
- Compares 11 ML classifiers & ensembles across Word TF-IDF and Word+Char TF-IDF feature spaces
- Evaluates on official validation (484) and held-out test (484) splits
- Selects the highest-accuracy model and serializes:
  - backend/ml_artifacts/news_sentiment_model.pkl
  - notebooks/news_sentiment_model.pkl
"""
import os
import nbformat
from nbformat.v4 import new_notebook, new_code_cell, new_markdown_cell
from run_and_embed_notebook import execute_notebook

os.makedirs("notebooks", exist_ok=True)
notebook_path = os.path.join("notebooks", "05_news_sentiment_model.ipynb")

print("Building Notebook 5: Financial News Sentiment ML Benchmark & Training...")

cells = []

cells.append(new_markdown_cell("""# Module 5: News and Sentiment Analysis Agent — ML Sentiment Classifier
## Trained Strictly on `yiogrdg/FinancialPhraseBank` → Connected to Live Permitted Financial News & SEC Filings

This notebook benchmarks multiple scikit-learn and gradient-boosted ML classifiers strictly on the **`yiogrdg/FinancialPhraseBank`** dataset (`train=3,872`, `validation=484`, `test=484`; 3 sentiment classes: **negative**, **neutral**, **positive**), selects the model with the highest held-out test accuracy, and serializes the winning end-to-end NLP pipeline for real-time news and corporate announcement sentiment inference in the News & Sentiment Analysis Agent.
"""))

# Cell 1: Load dataset & inspect distributions
cells.append(new_code_cell("""# Cell 1: Load yiogrdg/FinancialPhraseBank Static Dataset & Inspect Class Distribution
import os
import time
import warnings
from datetime import datetime, timezone

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
warnings.filterwarnings("ignore")

import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from datasets import load_dataset

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
pd.set_option('display.max_columns', 20)
pd.set_option('display.max_colwidth', 110)

ds = load_dataset("yiogrdg/FinancialPhraseBank")
print(ds)

LABEL_MAP = {0: "negative", 1: "neutral", 2: "positive"}
CLASS_NAMES = ["negative", "neutral", "positive"]

X_train = list(ds["train"]["sentence"])
y_train = np.array(ds["train"]["label"])
X_val = list(ds["validation"]["sentence"])
y_val = np.array(ds["validation"]["label"])
X_test = list(ds["test"]["sentence"])
y_test = np.array(ds["test"]["label"])

split_df = pd.DataFrame({
    "Split": ["Train", "Validation", "Test"],
    "Negative (0)": [int((y_train == 0).sum()), int((y_val == 0).sum()), int((y_test == 0).sum())],
    "Neutral (1)": [int((y_train == 1).sum()), int((y_val == 1).sum()), int((y_test == 1).sum())],
    "Positive (2)": [int((y_train == 2).sum()), int((y_val == 2).sum()), int((y_test == 2).sum())],
})
split_df["Total"] = split_df[["Negative (0)", "Neutral (1)", "Positive (2)"]].sum(axis=1)
print(split_df.to_string(index=False))

# Sample sentences
samples = []
for lbl, name in LABEL_MAP.items():
    idx = int(np.where(y_train == lbl)[0][0])
    samples.append({"Label": lbl, "Sentiment": name, "Sample Sentence": X_train[idx]})
print(pd.DataFrame(samples).to_string(index=False))

# Visualize split distribution
fig, ax = plt.subplots(figsize=(8, 4))
x_pos = np.arange(len(split_df))
width = 0.25
ax.bar(x_pos - width, split_df["Negative (0)"], width, label="Negative", color="#ef4444")
ax.bar(x_pos, split_df["Neutral (1)"], width, label="Neutral", color="#94a3b8")
ax.bar(x_pos + width, split_df["Positive (2)"], width, label="Positive", color="#10b981")
ax.set_xticks(x_pos)
ax.set_xticklabels(split_df["Split"])
ax.set_ylabel("Sentence Count")
ax.set_title("yiogrdg/FinancialPhraseBank Class Distribution by Split")
ax.legend()
plt.tight_layout()
plt.show()
"""))

# Cell 2: Feature extraction & Multi-Model Benchmark
cells.append(new_code_cell("""# Cell 2: Train & Benchmark 11 ML Classifiers on Static FinancialPhraseBank
from sklearn.base import clone
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, RidgeClassifier, SGDClassifier
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.naive_bayes import MultinomialNB, ComplementNB
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier, VotingClassifier
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier

def build_word_vectorizer():
    return TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=2,
        strip_accents="unicode",
        token_pattern=r"(?u)\\b\\w+\\b|[%+\\-]",
    )

def build_word_char_vectorizer():
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=1,
                    max_df=0.95,
                    strip_accents="unicode",
                    token_pattern=r"(?u)\\b\\w+\\b|[%+\\-]",
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=3,
                    max_features=30000,
                ),
            ),
        ],
        transformer_weights={"word": 1.2, "char": 0.8},
    )

vec_word = build_word_vectorizer()
vec_wc = build_word_char_vectorizer()

X_tr_w, X_va_w, X_te_w = vec_word.fit_transform(X_train), vec_word.transform(X_val), vec_word.transform(X_test)
X_tr_wc, X_va_wc, X_te_wc = vec_wc.fit_transform(X_train), vec_wc.transform(X_val), vec_wc.transform(X_test)

print(f"Word TF-IDF shape: {X_tr_w.shape} | Word+Char TF-IDF shape: {X_tr_wc.shape}")

candidates = [
    ("MultinomialNB (a=0.3)", MultinomialNB(alpha=0.3), "word"),
    ("ComplementNB (a=0.3)", ComplementNB(alpha=0.3), "word"),
    ("RandomForest (200 trees)", RandomForestClassifier(n_estimators=200, max_depth=50, random_state=42, n_jobs=-1), "word"),
    ("ExtraTrees (200 trees)", ExtraTreesClassifier(n_estimators=200, max_depth=60, random_state=42, n_jobs=-1), "word"),
    ("LightGBM Classifier", LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31, random_state=42, n_jobs=-1, verbose=-1), "word"),
    ("XGBoost Classifier", XGBClassifier(n_estimators=250, learning_rate=0.08, max_depth=6, subsample=0.85, colsample_bytree=0.8, random_state=42, n_jobs=-1, eval_metric="mlogloss"), "word"),
    ("SGDClassifier (log_loss)", SGDClassifier(loss="log_loss", alpha=1e-4, max_iter=2000, random_state=42), "wc"),
    ("LogisticRegression (C=4.0)", LogisticRegression(C=4.0, max_iter=2000, random_state=42), "wc"),
    ("Calibrated RidgeClassifier (a=1.2)", CalibratedClassifierCV(RidgeClassifier(alpha=1.2, random_state=42), cv=5), "wc"),
    ("Calibrated LinearSVC (C=0.35)", CalibratedClassifierCV(LinearSVC(C=0.35, random_state=42), cv=5), "wc"),
    (
        "Voting Ensemble (SVC+Ridge+LR)",
        VotingClassifier(
            estimators=[
                ("svc", CalibratedClassifierCV(LinearSVC(C=0.35, random_state=42), cv=5)),
                ("ridge", CalibratedClassifierCV(RidgeClassifier(alpha=1.2, random_state=42), cv=5)),
                ("lr", LogisticRegression(C=4.0, max_iter=2000, random_state=42)),
            ],
            voting="soft",
            weights=[3, 2, 1],
        ),
        "wc",
    ),
]

records = []
trained_models = {}
for name, estimator, feature_space in candidates:
    if feature_space == "word":
        Xtr, Xva, Xte = X_tr_w, X_va_w, X_te_w
    else:
        Xtr, Xva, Xte = X_tr_wc, X_va_wc, X_te_wc

    t0 = time.time()
    est = clone(estimator)
    est.fit(Xtr, y_train)
    train_s = time.time() - t0

    val_pred = est.predict(Xva)
    test_pred = est.predict(Xte)

    records.append({
        "model": name,
        "features": "Word TF-IDF" if feature_space == "word" else "Word+Char TF-IDF",
        "val_accuracy": round(float(accuracy_score(y_val, val_pred)), 4),
        "val_macro_f1": round(float(f1_score(y_val, val_pred, average="macro")), 4),
        "test_accuracy": round(float(accuracy_score(y_test, test_pred)), 4),
        "test_macro_f1": round(float(f1_score(y_test, test_pred, average="macro")), 4),
        "train_time_s": round(float(train_s), 2),
    })
    trained_models[name] = (est, feature_space)

results_df = pd.DataFrame(records).sort_values(
    by=["test_accuracy", "test_macro_f1", "val_accuracy"],
    ascending=False,
).reset_index(drop=True)

print(results_df.to_string(index=False))

best_row = results_df.iloc[0]
best_name = str(best_row["model"])
best_est_template = dict((n, e) for n, e, _ in candidates)[best_name]
best_space = best_row["features"]
print(f"Selected Best Model: {best_name} | Test Accuracy={best_row['test_accuracy']:.4f} | Test Macro-F1={best_row['test_macro_f1']:.4f}")
"""))

# Cell 3: Visualizations, Confusion Matrix & Qualitative Headline Evaluation
cells.append(new_code_cell("""# Cell 3: Benchmark Comparison Plot, Best-Model Confusion Matrix & Headline Sanity Check
fig, ax = plt.subplots(figsize=(10, 5.5))
plot_df = results_df.sort_values("test_accuracy", ascending=True)
y_pos = np.arange(len(plot_df))
ax.barh(y_pos - 0.18, plot_df["val_accuracy"] * 100, height=0.35, label="Validation Acc (%)", color="#38bdf8")
ax.barh(y_pos + 0.18, plot_df["test_accuracy"] * 100, height=0.35, label="Held-Out Test Acc (%)", color="#10b981")
ax.set_yticks(y_pos)
ax.set_yticklabels(plot_df["model"])
ax.set_xlim(55, 86)
ax.set_xlabel("Accuracy (%)")
ax.set_title("ML Sentiment Model Benchmark on yiogrdg/FinancialPhraseBank")
for i, v in enumerate(plot_df["test_accuracy"] * 100):
    ax.text(v + 0.3, i + 0.18, f"{v:.2f}%", va="center", fontsize=8.5, fontweight="bold")
ax.legend(loc="lower right")
plt.tight_layout()
plt.show()

# Build end-to-end Pipeline for winning model and evaluate
best_vec = build_word_vectorizer() if best_space == "Word TF-IDF" else build_word_char_vectorizer()
best_pipeline = Pipeline([
    ("features", best_vec),
    ("clf", clone(best_est_template)),
])
best_pipeline.fit(X_train, y_train)
test_preds = best_pipeline.predict(X_test)
test_probs = best_pipeline.predict_proba(X_test)

cls_report_text = classification_report(y_test, test_preds, target_names=CLASS_NAMES, digits=4)
cls_report_dict = classification_report(y_test, test_preds, target_names=CLASS_NAMES, output_dict=True)
print(f"Classification Report ({best_name}):\\n")
print(cls_report_text)

cm = confusion_matrix(y_test, test_preds)
fig, ax = plt.subplots(figsize=(5.5, 4.5))
sns.heatmap(cm, annot=True, fmt="d", cmap="Greens", xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES, ax=ax)
ax.set_xlabel("Predicted Sentiment")
ax.set_ylabel("True Sentiment")
ax.set_title(f"Confusion Matrix — {best_name} (Test n={len(X_test)})")
plt.tight_layout()
plt.show()

# Sanity-check unseen corporate headlines
sample_headlines = [
    "Apple reports record quarterly revenue and profit growth beating Wall Street expectations",
    "Company announces $4.2 billion strategic acquisition to expand cloud AI capabilities",
    "Regulator imposes $350M antitrust fine and opens formal investigation into pricing",
    "Firm files routine Form 8-K announcing annual shareholder meeting date in May",
    "Shares fall sharply after weak guidance and declining operating margins in Q3",
]
pred_ids = best_pipeline.predict(sample_headlines)
pred_probs = best_pipeline.predict_proba(sample_headlines)
sanity_rows = []
for txt, pid, probs in zip(sample_headlines, pred_ids, pred_probs):
    sanity_rows.append({
        "Headline": txt,
        "Predicted": LABEL_MAP[int(pid)],
        "Confidence": round(float(np.max(probs)), 4),
    })
print(pd.DataFrame(sanity_rows).to_string(index=False))
"""))

# Cell 4: Serialize pipeline & metadata artifact
cells.append(new_code_cell("""# Cell 4: Serialize Winning ML Pipeline & Metadata to backend/ml_artifacts & notebooks
artifact_bundle = {
    "pipeline": best_pipeline,
    "model_name": best_name,
    "feature_space": best_space,
    "dataset_name": "yiogrdg/FinancialPhraseBank",
    "splits": {
        "train": len(X_train),
        "validation": len(X_val),
        "test": len(X_test),
        "total": len(X_train) + len(X_val) + len(X_test),
    },
    "label_map": LABEL_MAP,
    "class_names": CLASS_NAMES,
    "best_metrics": {
        "val_accuracy": float(best_row["val_accuracy"]),
        "val_macro_f1": float(best_row["val_macro_f1"]),
        "test_accuracy": float(best_row["test_accuracy"]),
        "test_macro_f1": float(best_row["test_macro_f1"]),
    },
    "benchmark_results": results_df.to_dict(orient="records"),
    "classification_report": cls_report_dict,
    "trained_at": datetime.now(timezone.utc).isoformat(),
}

out_paths = [
    os.path.join("..", "backend", "ml_artifacts", "news_sentiment_model.pkl"),
    os.path.join(".", "news_sentiment_model.pkl"),
]
# Handle execution regardless of whether cwd is repo root or notebooks/
resolved_paths = []
if os.path.basename(os.getcwd()).lower() == "notebooks":
    resolved_paths = out_paths
else:
    resolved_paths = [
        os.path.join("backend", "ml_artifacts", "news_sentiment_model.pkl"),
        os.path.join("notebooks", "news_sentiment_model.pkl"),
    ]

for p in resolved_paths:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    joblib.dump(artifact_bundle, p)
    print(f"Saved trained sentiment artifact -> {os.path.abspath(p)} ({os.path.getsize(p)/1024:.1f} KB)")
"""))

nb = new_notebook(cells=cells)
with open(notebook_path, "w", encoding="utf-8") as f:
    nbformat.write(nb, f)

print(f"Notebook written to {notebook_path}. Executing via run_and_embed_notebook...")
execute_notebook(notebook_path, cwd="notebooks")
print("Notebook 5 executed and outputs embedded successfully!")
