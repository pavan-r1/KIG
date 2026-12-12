from pydantic import BaseModel, ConfigDict, Field


class CommodityCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    unit: str = Field(default="quintal", min_length=1, max_length=30)


class CommodityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str | None
    unit: str
    is_active: bool


class CommodityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    is_active: bool | None = None
