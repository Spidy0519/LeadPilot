"""Load the trained LeadPilot pipeline and compute lead scores and top-3 reasons."""

from __future__ import annotations

from functools import lru_cache
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_PATH = ROOT_DIR / "ml" / "model.joblib"

CAT_COLS = ["Lead Source", "What is your current occupation"]
NUM_COLS = ["TotalVisits", "Total Time Spent on Website", "Page Views Per Visit"]

NUMERIC_LABELS = {
    "TotalVisits": "Total visits",
    "Total Time Spent on Website": "Time spent on website",
    "Page Views Per Visit": "Pages per visit",
}

CATEGORICAL_LABELS = {
    "Lead Source": "Lead source",
    "What is your current occupation": "Occupation",
}


def _smoke_test_model(model: Any) -> None:
    """Verify the unpickled pipeline can predict and expose feature coefficients."""
    sample_values = {
        "Lead Source": "Unknown",
        "What is your current occupation": "Unknown",
        "TotalVisits": 1.0,
        "Total Time Spent on Website": 10.0,
        "Page Views Per Visit": 1.0,
    }
    sample_df = pd.DataFrame([sample_values], columns=CAT_COLS + NUM_COLS)
    _ = model.predict_proba(sample_df)
    _ = _extract_top_reasons(model, sample_df, sample_values, top_k=1)


def _retrain_default_model() -> None:
    """Rebuild ml/model.joblib under the active scikit-learn runtime."""
    from ml.train import train

    train()


@lru_cache(maxsize=2)
def _load_cached_model(resolved_path: str):
    path = Path(resolved_path)
    try:
        if path.exists():
            model = joblib.load(path)
            _smoke_test_model(model)
            return model
    except Exception as exc:
        logger.warning("Reloading ML model failed (%s); attempting retrain.", exc)

    if path == DEFAULT_MODEL_PATH.resolve():
        _retrain_default_model()
        model = joblib.load(path)
        _smoke_test_model(model)
        return model

    raise FileNotFoundError(
        f"Trained model not found or incompatible at {path}. Run `python ml/train.py`."
    )


def load_model(model_path: str | Path = DEFAULT_MODEL_PATH):
    """Load and cache the trained scikit-learn pipeline from disk."""
    return _load_cached_model(str(Path(model_path).resolve()))


def _clean_category(value: Any) -> str:
    """Normalize missing or placeholder categorical values to 'Unknown'."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "Unknown"
    text = str(value).strip()
    if not text or text == "Select":
        return "Unknown"
    return text


def _clean_number(value: Any) -> float:
    """Coerce numeric inputs to float, returning NaN when missing or invalid."""
    if value is None or value == "":
        return float("nan")
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _score_to_label(score: int) -> str:
    """Map numeric 0-100 score to Hot, Warm, or Cold."""
    if score >= 70:
        return "Hot"
    if score >= 40:
        return "Warm"
    return "Cold"


def _format_feature_label(raw_name: str, row_values: dict[str, Any]) -> str:
    """Convert a ColumnTransformer output name into a readable label."""
    if raw_name.startswith("cat__"):
        remainder = raw_name[len("cat__") :]
        for col, prefix_label in CATEGORICAL_LABELS.items():
            col_prefix = f"{col}_"
            if remainder.startswith(col_prefix):
                category_value = remainder[len(col_prefix) :]
                return f"{prefix_label}: {category_value}"
        return remainder

    if raw_name.startswith("num__"):
        col = raw_name[len("num__") :]
        label = NUMERIC_LABELS.get(col, col)
        raw_val = row_values.get(col)
        if raw_val is not None and not pd.isna(raw_val):
            if col == "Total Time Spent on Website":
                return f"{label} ({int(round(float(raw_val)))}s)"
            if col == "TotalVisits":
                return f"{label} ({int(round(float(raw_val)))})"
            return f"{label} ({round(float(raw_val), 1)})"
        return label

    return raw_name


def _extract_top_reasons(
    model: Any, row_df: pd.DataFrame, row_values: dict[str, Any], top_k: int = 3
) -> list[dict[str, Any]]:
    """Compute top-k signed feature contributions (transformed_value * coef)."""
    preprocessor = model.named_steps["columntransformer"]
    classifier = model.named_steps["logisticregression"]

    transformed = preprocessor.transform(row_df)
    values = (
        transformed.toarray()[0]
        if hasattr(transformed, "toarray")
        else np.asarray(transformed)[0]
    )
    contributions = values * classifier.coef_[0]
    feature_names = preprocessor.get_feature_names_out()

    items: list[tuple[float, str, float]] = []
    for raw_name, val, contrib in zip(feature_names, values, contributions):
        # Skip inactive one-hot categories and zero-impact features.
        if raw_name.startswith("cat__") and abs(float(val)) < 1e-12:
            continue
        contrib_float = float(contrib)
        if abs(contrib_float) < 1e-9:
            continue
        items.append((abs(contrib_float), str(raw_name), contrib_float))

    items.sort(key=lambda item: item[0], reverse=True)

    reasons: list[dict[str, Any]] = []
    for _, raw_name, contrib_float in items[:top_k]:
        direction = "up" if contrib_float > 0 else "down"
        effect_text = "raises score" if contrib_float > 0 else "lowers score"
        label = _format_feature_label(raw_name, row_values)
        reasons.append(
            {
                "feature": label,
                "direction": direction,
                "impact": round(contrib_float, 4),
                "text": f"{label} ({effect_text})",
            }
        )
    return reasons


def score_lead(
    lead_source: Any = None,
    occupation: Any = None,
    total_visits: Any = 1,
    time_spent: Any = 0,
    pages_per_visit: Any = 1.0,
    model_path: str | Path = DEFAULT_MODEL_PATH,
) -> dict[str, Any]:
    """Score a single enquiry and return score (0-100), label, and top 3 reasons."""
    model = load_model(model_path)

    row_values = {
        "Lead Source": _clean_category(lead_source),
        "What is your current occupation": _clean_category(occupation),
        "TotalVisits": _clean_number(total_visits),
        "Total Time Spent on Website": _clean_number(time_spent),
        "Page Views Per Visit": _clean_number(pages_per_visit),
    }
    row_df = pd.DataFrame([row_values], columns=CAT_COLS + NUM_COLS)

    probability = float(model.predict_proba(row_df)[0, 1])
    score = max(0, min(100, int(round(probability * 100))))
    label = _score_to_label(score)
    reasons = _extract_top_reasons(model, row_df, row_values, top_k=3)

    return {
        "score": score,
        "label": label,
        "reasons": reasons,
    }
