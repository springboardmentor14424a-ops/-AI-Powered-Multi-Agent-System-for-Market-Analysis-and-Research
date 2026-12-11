import os, json, joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score

os.makedirs("backend/ml/sentiment_analysis/models", exist_ok=True)

samples = [
    ("Company reports record quarterly revenue beating Wall Street profit estimates", "Positive", "Earnings & Guidance"),
    ("Net profit surges 28 percent year over year on strong margin expansion", "Positive", "Earnings & Guidance"),
    ("Management raises full year earnings guidance and announces share buyback", "Positive", "Earnings & Guidance"),
    ("Strong Q3 results beat analyst expectations with higher dividend payout", "Positive", "Earnings & Guidance"),
    ("Operating profit jumps sharply driven by robust order book and revenue growth", "Positive", "Earnings & Guidance"),
    ("Company announces strategic acquisition to expand cloud and AI capabilities", "Positive", "M&A & Strategic Deals"),
    ("Signs landmark multi-year partnership deal with global enterprise client", "Positive", "M&A & Strategic Deals"),
    ("Completes accretive merger expected to boost earnings per share next year", "Positive", "M&A & Strategic Deals"),
    ("Receives regulatory approval for new flagship product launch ahead of schedule", "Positive", "Regulatory & Legal"),
    ("Regulator clears major drug approval opening multibillion dollar market", "Positive", "Regulatory & Legal"),
    ("Launches next generation AI platform seeing rapid enterprise adoption", "Positive", "Product & Operations"),
    ("Top brokerage upgrades stock to buy and raises price target significantly", "Positive", "Analyst & Market Action"),
    ("Quarterly profit plunges 35 percent missing revenue and margin forecasts", "Negative", "Earnings & Guidance"),
    ("Company slashes full year revenue guidance citing weak customer demand", "Negative", "Earnings & Guidance"),
    ("Posts unexpected quarterly net loss as operating expenses surge", "Negative", "Earnings & Guidance"),
    ("Earnings miss estimates sharply amid slowing sales and margin compression", "Negative", "Earnings & Guidance"),
    ("Regulator launches formal antitrust investigation into business practices", "Negative", "Regulatory & Legal"),
    ("Hit with heavy regulatory fine for compliance and disclosure violations", "Negative", "Regulatory & Legal"),
    ("Terminates proposed acquisition after regulatory opposition and financing hurdles", "Negative", "M&A & Strategic Deals"),
    ("Deal talks collapse leaving strategic expansion plans in doubt", "Negative", "M&A & Strategic Deals"),
    ("Recalls defective product batch facing supply chain disruption", "Negative", "Product & Operations"),
    ("Chief financial officer resigns abruptly sparking governance concerns", "Negative", "Product & Operations"),
    ("Brokerage downgrades stock to sell citing stretched valuation and weak growth", "Negative", "Analyst & Market Action"),
    ("Analyst cuts price target warning of earnings downside risk", "Negative", "Analyst & Market Action"),
    ("Company schedules quarterly earnings conference call for next Thursday", "Neutral", "Earnings & Guidance"),
    ("Maintains unchanged full year revenue guidance in line with consensus", "Neutral", "Earnings & Guidance"),
    ("Provides routine update on ongoing merger integration timeline", "Neutral", "M&A & Strategic Deals"),
    ("Evaluates potential strategic options for non-core subsidiary unit", "Neutral", "M&A & Strategic Deals"),
    ("Files standard annual regulatory disclosures with stock exchange", "Neutral", "Regulatory & Legal"),
    ("Submits routine compliance filing following annual shareholder meeting", "Neutral", "Regulatory & Legal"),
    ("Hosts annual investor day presentation outlining long term roadmap", "Neutral", "Product & Operations"),
    ("Appoints veteran executive to board committee in scheduled transition", "Neutral", "Product & Operations"),
    ("Brokerage initiates coverage with neutral hold rating and balanced outlook", "Neutral", "Analyst & Market Action"),
    ("Trading volume remains steady as investors await upcoming earnings report", "Neutral", "Analyst & Market Action"),
]
df = pd.DataFrame(samples * 5, columns=["headline", "sentiment", "event_category"])
df.to_csv("backend/ml/sentiment_analysis/models/financial_news_snapshot.csv", index=False)

X_train, X_test, y_train, y_test = train_test_split(df["headline"], df["sentiment"], test_size=0.20, random_state=42, stratify=df["sentiment"])

models = {
    "Multinomial Naive Bayes": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), MultinomialNB()),
    "KNN (Cosine)": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), KNeighborsClassifier(n_neighbors=5, metric="cosine")),
    "Logistic Regression": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=5.0, max_iter=1000)),
    "SVM (Linear)": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), SVC(C=2.0, kernel="linear", probability=True, random_state=42)),
    "Random Forest": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), RandomForestClassifier(n_estimators=200, random_state=42)),
}

results, trained = {}, {}
for name, clf in models.items():
    clf.fit(X_train, y_train)
    results[name] = round(accuracy_score(y_test, clf.predict(X_test)) * 100, 2)
    trained[name] = clf
    print(f"Sentiment Classifier — {name}: {results[name]}%")

best_name = max(results, key=results.get)
joblib.dump(trained[best_name], "backend/ml/sentiment_analysis/models/sentiment_agent_model.joblib")

Xe_train, Xe_test, ye_train, ye_test = train_test_split(df["headline"], df["event_category"], test_size=0.20, random_state=42, stratify=df["event_category"])
event_clf = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=5.0, max_iter=1000))
event_clf.fit(Xe_train, ye_train)
joblib.dump(event_clf, "backend/ml/sentiment_analysis/models/event_classifier_model.joblib")
print(f"Event Catalyst Classifier Accuracy: {round(accuracy_score(ye_test, event_clf.predict(Xe_test)) * 100, 2)}%")
