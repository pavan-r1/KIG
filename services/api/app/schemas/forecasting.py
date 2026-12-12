from datetime import date

from pydantic import BaseModel


class ForecastDatasetItem(BaseModel):
    price_date: date
    modal_price: float
    day_of_week: int
    month: int
    lag_1: float
    lag_7: float
    rolling_mean_7: float


class ForecastDatasetResponse(BaseModel):
    commodity_id: int
    market_id: int
    total_records: int
    usable_records: int
    sufficient_data: bool
    message: str
    dataset: list[ForecastDatasetItem]
