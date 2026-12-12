from datetime import date

from pydantic import BaseModel, ConfigDict


class FarmerMarketPriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    commodity_id: int
    commodity_name: str
    commodity_category: str | None

    market_id: int
    market_name: str
    state: str
    district: str
    village_or_city: str | None

    price_date: date
    min_price: float
    modal_price: float
    max_price: float
    price_unit: str
    source: str
