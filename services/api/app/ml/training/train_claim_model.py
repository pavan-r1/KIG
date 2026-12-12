from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = MODEL_DIR / "claim_risk_model.joblib"

# Synthetic labels keep the demo runnable; this is not a validated fraud model.
np.random.seed(42)
n = 5000
data = pd.DataFrame({
    "claimed_loss_amount": np.random.uniform(1000, 100000, n),
    "land_area_acres": np.random.uniform(0.5, 20, n),
    "previous_claims": np.random.randint(0, 6, n),
    "claim_crop_area_ratio": np.random.uniform(0.1, 1.5, n),
    "evidence_location_present": np.random.randint(0, 2, n),
})
risk_rule = (
    (data["claim_crop_area_ratio"] > 1.0)
    | ((data["previous_claims"] >= 3) & (data["claimed_loss_amount"] > 50000))
    | (data["evidence_location_present"] == 0)
)
data["label"] = risk_rule.astype(int)
FEATURES = [
    "claimed_loss_amount",
    "land_area_acres",
    "previous_claims",
    "claim_crop_area_ratio",
    "evidence_location_present",
]
X_train, X_test, y_train, y_test = train_test_split(
    data[FEATURES], data["label"], test_size=0.2, random_state=42, stratify=data["label"]
)
model = RandomForestClassifier(
    n_estimators=150, max_depth=10, random_state=42, class_weight="balanced"
)
model.fit(X_train, y_train)
print("Synthetic prototype evaluation only (not real-world fraud validation):")
print(classification_report(y_test, model.predict(X_test)))
joblib.dump({"model": model, "features": FEATURES, "model_type": "synthetic_prototype"}, MODEL_PATH)
print(f"Model saved to: {MODEL_PATH}")
