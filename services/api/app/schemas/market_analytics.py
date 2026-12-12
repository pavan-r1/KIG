from datetime import date

from pydantic import BaseModel


class MarketPriceHistoryItem(BaseModel):
    price_date: date
    min_price: float
    modal_price: float
    max_price: float
    price_unit: str


class MarketPriceSummary(BaseModel):
    commodity_id: int
    market_id: int
    records_count: int
    average_modal_price: float
    lowest_recorded_min_price: float
    highest_recorded_max_price: float
    price_unit: str


class MandiPriceComparisonItem(BaseModel):
    market_id: int
    market_name: str
    state: str
    district: str
    average_modal_price: float
    records_count: int
    price_unit: str
