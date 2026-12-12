from datetime import date, timedelta
from pathlib import Path
import pickle

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

import app.database.postgres as postgres
from app.models.market_price import MarketPrice
from app.models.mandi_market import MandiMarket
from app.models.commodity import Commodity

router = APIRouter(
    prefix="/price-prediction",
    tags=["Price Prediction"],
)

MODEL_PATH = (
    Path(__file__).resolve().parents[2]
    / "ml"
    / "tomato_price_model.pkl"
)

@router.get("/tomato")
async def predict_tomato_price(
    market_id: int = Query(..., gt=0),
):
    if not MODEL_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Forecast model has not been trained yet.",
        )

    postgres.initialize_database()

    try:
        async with postgres.SessionLocal() as db:

            # Verify market exists
            market_result = await db.execute(
                select(MandiMarket).where(
                    MandiMarket.id == market_id,
                    MandiMarket.is_active.is_(True),
                )
            )

            market = market_result.scalar_one_or_none()

            if market is None:
                raise HTTPException(
                    status_code=404,
                    detail="Market not found or inactive.",
                )

            # Get the 7 latest Tomato prices for this market
            price_result = await db.execute(
                select(MarketPrice)
                .where(
                    MarketPrice.commodity_id == 1,
                    MarketPrice.market_id == market_id,
                )
                .order_by(MarketPrice.price_date.desc())
                .limit(7)
            )

            records = list(price_result.scalars().all())

            if len(records) < 7:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "At least 7 historical price records "
                        "are required for this prediction."
                    ),
                )

            records.reverse()

            prices = [
                float(record.modal_price)
                for record in records
            ]

            latest_date = records[-1].price_date
            prediction_date = latest_date + timedelta(days=1)

            lag_1 = prices[-1]
            lag_7 = prices[0]
            rolling_mean_7 = float(np.mean(prices))

            features = np.array(
                [
                    [
                        market_id,
                        lag_1,
                        lag_7,
                        rolling_mean_7,
                        prediction_date.month,
                        prediction_date.weekday(),
                    ]
                ],
                dtype=float,
            )

            with open(MODEL_PATH, "rb") as file:
                model_bundle = pickle.load(file)

            mean = model_bundle["feature_mean"]
            std = model_bundle["feature_std"]
            coefficients = model_bundle["coefficients"]

            std = np.where(std == 0, 1.0, std)

            scaled_features = (features - mean) / std

            final_features = np.column_stack(
                [
                    np.ones(len(scaled_features)),
                    scaled_features,
                ]
            )

            predicted_price = float(
                final_features @ coefficients
            )

            return {
                "success": True,
                "commodity": "Tomato",
                "market_id": market.id,
                "market_name": market.name,
                "district": market.district,
                "state": market.state,
                "latest_price_date": str(latest_date),
                "prediction_date": str(prediction_date),
                "predicted_modal_price": round(
                    predicted_price, 2
                ),
                "price_unit": "INR/quintal",
                "model": model_bundle["model_name"],
                "note": (
                    "Experimental prediction based on "
                    "available historical market data."
                ),
            }

    finally:
        await postgres.close_database()