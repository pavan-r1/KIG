from pydantic import BaseModel, ConfigDict, Field


class MandiMarketCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    market_code: str | None = Field(default=None, max_length=50)
    state: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    village_or_city: str | None = Field(default=None, max_length=100)


class MandiMarketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    market_code: str | None
    state: str
    district: str
    village_or_city: str | None
    is_active: bool
