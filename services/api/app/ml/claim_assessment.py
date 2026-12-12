
from pathlib import Path

import joblib
import pandas as pd

MODEL_PATH = (
    Path(__file__).resolve().parent
    / "models"
    / "claim_risk_model.joblib"
)

_model_bundle = None


def load_model():
    global _model_bundle

    if _model_bundle is None:
        if not MODEL_PATH.exists():
            raise RuntimeError(
                "Claim risk model not found. "
                "Train the model first."
            )

        _model_bundle = joblib.load(MODEL_PATH)

    return _model_bundle


def assess_claim(features: dict):
    bundle = load_model()

    model = bundle["model"]
    feature_names = bundle["features"]

    input_data = pd.DataFrame(
        [[features[name] for name in feature_names]],
        columns=feature_names,
    )

    probability = float(model.predict_proba(input_data)[0][1])

    if probability < 0.30:
        risk_level = "low"
    elif probability < 0.70:
        risk_level = "medium"
    else:
        risk_level = "high"

    return {
        "risk_score": round(probability * 100, 2),
        "risk_level": risk_level,
        "model_type": bundle["model_type"],
        "explanation": (
            "This is a synthetic-data prototype score. "
            "It is not a verified fraud probability and "
            "must not be used as the basis for rejecting a claim."
        ),
    }
