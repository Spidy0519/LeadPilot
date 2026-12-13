"""Train the LeadPilot Logistic Regression lead-scoring pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ML_DIR = Path(__file__).resolve().parent
DATA_CANDIDATES = ["Leads X Education.csv", "Lead_Scoring.csv"]
MODEL_PATH = ML_DIR / "model.joblib"
METADATA_PATH = ML_DIR / "metadata.json"

CAT_COLS = ["Lead Source", "What is your current occupation"]
NUM_COLS = ["TotalVisits", "Total Time Spent on Website", "Page Views Per Visit"]
TARGET_COL = "Converted"


def resolve_dataset_path() -> Path:
    """Locate the training CSV inside the ml directory."""
    for name in DATA_CANDIDATES:
        candidate = ML_DIR / name
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"Dataset not found in {ML_DIR}. Expected one of: {', '.join(DATA_CANDIDATES)}"
    )


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Clean categorical and numeric columns without leaking post-enquiry fields."""
    features = df[CAT_COLS + NUM_COLS].copy()
    for col in CAT_COLS:
        series = features[col].replace(["Select", ""], pd.NA).fillna("Unknown")
        features[col] = series.astype(str).str.strip().replace("", "Unknown")
    for col in NUM_COLS:
        features[col] = pd.to_numeric(features[col], errors="coerce")
    return features


def build_pipeline():
    """Construct the preprocessing and Logistic Regression pipeline."""
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS),
            (
                "num",
                make_pipeline(SimpleImputer(strategy="median"), StandardScaler()),
                NUM_COLS,
            ),
        ]
    )
    return make_pipeline(preprocessor, LogisticRegression(max_iter=1000))


def train() -> None:
    """Load data, train and evaluate the model, and export model.joblib + metadata.json."""
    dataset_path = resolve_dataset_path()
    df = pd.read_csv(dataset_path)

    X = prepare_features(df)
    y = df[TARGET_COL].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )

    model = build_pipeline()
    model.fit(X_train, y_train)

    probabilities = model.predict_proba(X_test)[:, 1]
    predictions = probabilities >= 0.5
    roc_auc = float(roc_auc_score(y_test, probabilities))
    report_text = classification_report(y_test, predictions)
    report_dict = classification_report(y_test, predictions, output_dict=True)

    print(f"Dataset: {dataset_path.name} ({len(df)} rows)")
    print(report_text)
    print(f"ROC-AUC: {roc_auc:.4f}")

    joblib.dump(model, MODEL_PATH)

    categories = {
        col: [
            val
            for val in X[col].value_counts().index.tolist()
            if val != "Unknown"
        ]
        for col in CAT_COLS
    }
    metadata = {
        "dataset": dataset_path.name,
        "total_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "conversion_rate": round(float(y.mean()), 4),
        "features": {
            "categorical": CAT_COLS,
            "numeric": NUM_COLS,
        },
        "categories": categories,
        "thresholds": {"hot": 70, "warm": 40},
        "metrics": {
            "roc_auc": round(roc_auc, 4),
            "accuracy": round(float(report_dict["accuracy"]), 4),
            "converted_precision": round(float(report_dict["1"]["precision"]), 4),
            "converted_recall": round(float(report_dict["1"]["recall"]), 4),
            "converted_f1": round(float(report_dict["1"]["f1-score"]), 4),
        },
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Saved model to {MODEL_PATH}")
    print(f"Saved metadata to {METADATA_PATH}")


if __name__ == "__main__":
    train()
