from pathlib import Path
import re
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "FinancialPhraseBank" / "Sentences_75Agree.txt"
MODEL_OUT = BASE_DIR / "news_sentiment_model.pkl"


def normalize_headline(text: str) -> str:
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", str(text or ""))
    cleaned = re.sub(r"[^a-zA-Z0-9%$₹.\-\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def normalize_label(raw: str) -> str:
    val = str(raw or "").strip().lower()
    if val in {"positive", "pos", "bullish", "1"}:
        return "Positive"
    if val in {"negative", "neg", "bearish", "-1"}:
        return "Negative"
    return "Neutral"


def load_phrasebank(path: Path) -> list[dict]:
    if not path.exists() and path.with_suffix("").exists():
        path = path.with_suffix("")

    records = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or "@" not in line:
                continue
            sentence, sentiment = line.rsplit("@", 1)
            norm_text = normalize_headline(sentence)
            if norm_text:
                records.append({
                    "text": norm_text,
                    "label": normalize_label(sentiment),
                })
    return records


def train_and_save(records: list[dict]) -> Pipeline:
    texts = [r["text"] for r in records]
    labels = [r["label"] for r in records]

    X_train, X_val, y_train, y_val = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=8000, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    pipeline.fit(X_train, y_train)

    print(classification_report(y_val, pipeline.predict(X_val), zero_division=0))
    joblib.dump(pipeline, MODEL_OUT)
    print(f"Saved trained sentiment model to: {MODEL_OUT}")
    return pipeline


if __name__ == "__main__":
    rows = load_phrasebank(DATA_FILE)
    print(f"Loaded {len(rows)} normalized records from {DATA_FILE.name}")
    train_and_save(rows)