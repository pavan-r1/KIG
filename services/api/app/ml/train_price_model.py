import asyncio
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select

import app.database.postgres as postgres
from app.models.market_price import MarketPrice


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "tomato_price_model.pkl"

FEATURES = [
    "market_id",
    "lag_1",
    "lag_7",
    "rolling_mean_7",
    "month",
    "weekday",
]


async def fetch_price_data():
    postgres.initialize_database()

    try:
        async with postgres.SessionLocal() as db:
            result = await db.execute(
                select(MarketPrice)
                .where(MarketPrice.commodity_id == 1)
                .order_by(
                    MarketPrice.market_id,
                    MarketPrice.price_date,
                )
            )

            records = result.scalars().all()

            return [
                {
                    "market_id": record.market_id,
                    "price_date": record.price_date,
                    "modal_price": float(record.modal_price),
                }
                for record in records
            ]

    finally:
        await postgres.close_database()


def build_dataset(records):
    df = pd.DataFrame(records)

    if df.empty:
        raise ValueError("No Tomato price records found.")

    df = df.sort_values(["market_id", "price_date"])

    rows = []

    for market_id, group in df.groupby("market_id"):
        group = group.sort_values("price_date").reset_index(drop=True)
        prices = group["modal_price"]

        for i in range(7, len(group)):
            current_date = group.loc[i, "price_date"]
            previous_prices = prices.iloc[i - 7:i]

            rows.append(
                {
                    "market_id": market_id,
                    "lag_1": float(prices.iloc[i - 1]),
                    "lag_7": float(prices.iloc[i - 7]),
                    "rolling_mean_7": float(previous_prices.mean()),
                    "month": current_date.month,
                    "weekday": current_date.weekday(),
                    "target": float(prices.iloc[i]),
                    "price_date": current_date,
                }
            )

    dataset = pd.DataFrame(rows)

    if len(dataset) < 10:
        raise ValueError(
            f"Only {len(dataset)} training samples available. "
            "At least 10 samples are required."
        )

    return dataset


def main_train(dataset):
    dataset = dataset.sort_values("price_date").reset_index(drop=True)

    split_index = int(len(dataset) * 0.8)

    train_data = dataset.iloc[:split_index]
    test_data = dataset.iloc[split_index:]

    if train_data.empty or test_data.empty:
        raise ValueError("Invalid training/test split.")

    X_train = train_data[FEATURES].to_numpy(dtype=float)
    y_train = train_data["target"].to_numpy(dtype=float)

    X_test = test_data[FEATURES].to_numpy(dtype=float)
    y_test = test_data["target"].to_numpy(dtype=float)

    # Standardize features using training data only.
    mean = X_train.mean(axis=0)
    std = X_train.std(axis=0)

    std[std == 0] = 1.0

    X_train_scaled = (X_train - mean) / std
    X_test_scaled = (X_test - mean) / std

    # Add intercept column.
    X_train_final = np.column_stack(
        [np.ones(len(X_train_scaled)), X_train_scaled]
    )

    X_test_final = np.column_stack(
        [np.ones(len(X_test_scaled)), X_test_scaled]
    )

    # Least-squares linear regression.
    coefficients = np.linalg.lstsq(
        X_train_final,
        y_train,
        rcond=None,
    )[0]

    predictions = X_test_final @ coefficients

    mae = np.mean(np.abs(y_test - predictions))
    rmse = np.sqrt(np.mean((y_test - predictions) ** 2))

    model_bundle = {
        "coefficients": coefficients,
        "feature_mean": mean,
        "feature_std": std,
        "features": FEATURES,
        "commodity_id": 1,
        "commodity_name": "Tomato",
        "model_name": "NumPy Linear Regression",
    }

    with open(MODEL_PATH, "wb") as file:
        pickle.dump(model_bundle, file)

    print("\n===== TRAINING RESULTS =====")
    print(f"Training samples: {len(X_train)}")
    print(f"Testing samples: {len(X_test)}")
    print(f"MAE: {mae:.2f}")
    print(f"RMSE: {rmse:.2f}")
    print(f"Model saved: {MODEL_PATH}")


async def main():
    records = await fetch_price_data()

    print(f"Historical records loaded: {len(records)}")

    dataset = build_dataset(records)

    print(f"Dataset samples generated: {len(dataset)}")

    main_train(dataset)


if __name__ == "__main__":
    asyncio.run(main())