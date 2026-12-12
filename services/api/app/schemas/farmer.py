
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class FarmerProfileUpdate(BaseModel):
    father_or_guardian_name: str | None = Field(default=None, max_length=150)
    village: str | None = Field(default=None, max_length=150)
    taluk: str | None = Field(default=None, max_length=150)
    district: str | None = Field(default=None, max_length=150)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)


class FarmerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    father_or_guardian_name: str | None
    village: str | None
    taluk: str | None
    district: str | None
    state: str
    postal_code: str | None
    total_land_acres: Decimal | None
    created_at: datetime


class LandCreate(BaseModel):
    survey_number: str | None = Field(default=None, max_length=100)
    village: str = Field(min_length=1, max_length=150)
    taluk: str = Field(min_length=1, max_length=150)
    district: str = Field(min_length=1, max_length=150)
    state: str = Field(default="Karnataka", max_length=100)
    area_acres: Decimal = Field(gt=0, le=100000)
    soil_type: str | None = Field(default=None, max_length=100)
    irrigation_source: str | None = Field(default=None, max_length=100)


class LandDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type: str
    original_filename: str
    mime_type: str | None
    uploaded_at: datetime


class LandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farmer_id: int
    survey_number: str | None
    village: str
    taluk: str
    district: str
    state: str
    area_acres: Decimal
    soil_type: str | None
    irrigation_source: str | None
    created_at: datetime
    documents: list[LandDocumentResponse] = Field(default_factory=list)


class CropCreate(BaseModel):
    season_id: int | None = None
    crop_name: str = Field(min_length=1, max_length=150)
    crop_variety: str | None = Field(default=None, max_length=150)
    sowing_date: date | None = None
    expected_harvest_date: date | None = None
    cultivated_area_acres: Decimal = Field(gt=0, le=100000)
    status: str = Field(
        default="growing",
        pattern="^(planned|growing|harvested)$",
    )


class CropResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    land_id: int
    season_id: int | None
    crop_name: str
    crop_variety: str | None
    sowing_date: date | None
    expected_harvest_date: date | None
    cultivated_area_acres: Decimal
    status: str
    created_at: datetime
