from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class MarketPriceCreate(BaseModel):
    commodity_id: int = Field(gt=0)
    market_id: int = Field(gt=0)
    price_date: date
    min_price: float = Field(ge=0)
    modal_price: float = Field(ge=0)
    max_price: float = Field(ge=0)
    price_unit: str = Field(default="quintal", min_length=1, max_length=30)
    source: str = Field(default="manual", min_length=1, max_length=100)


class MarketPriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    commodity_id: int
    market_id: int
    price_date: date
    min_price: float
    modal_price: float
    max_price: float
    price_unit: str
    source: str
