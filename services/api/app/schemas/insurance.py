
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


# --------------------------------------------------
# CREATE INSURANCE CLAIM
# --------------------------------------------------

class ClaimCreate(BaseModel):
    crop_id: int

    policy_number: str | None = Field(
        default=None,
        max_length=100,
    )

    insurance_provider: str | None = Field(
        default=None,
        max_length=150,
    )

    incident_type: str = Field(
        min_length=2,
        max_length=100,
    )

    incident_description: str | None = None

    estimated_loss_amount: Decimal | None = Field(
        default=None,
        ge=0,
    )


# --------------------------------------------------
# INSURANCE CLAIM RESPONSE
# --------------------------------------------------

class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_number: str
    farmer_id: int
    crop_id: int

    policy_number: str | None
    insurance_provider: str | None

    incident_type: str
    incident_description: str | None

    estimated_loss_amount: Decimal | None

    status: str

    ai_risk_score: Decimal | None
    ai_assessment_summary: str | None

    submitted_at: datetime
    updated_at: datetime


# --------------------------------------------------
# OFFICER CLAIM REVIEW
# --------------------------------------------------

class ClaimReviewRequest(BaseModel):
    status: str = Field(
        pattern="^(under_review|more_information_required|approved|rejected)$"
    )

    remarks: str | None = None


# --------------------------------------------------
# CLAIM STATUS HISTORY
# --------------------------------------------------

class ClaimHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_id: int

    previous_status: str | None
    new_status: str

    changed_by_user_id: int | None
    remarks: str | None

    changed_at: datetime


# --------------------------------------------------
# CLAIM DOCUMENT RESPONSE
# --------------------------------------------------

class ClaimDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_id: int

    document_type: str
    original_filename: str
    mime_type: str | None

    uploaded_at: datetime


# --------------------------------------------------
# OFFICER DOCUMENT VERIFICATION
# --------------------------------------------------

class ClaimDocumentReviewRequest(BaseModel):
    verification_status: str = Field(
        pattern="^(verified|rejected)$"
    )

    verification_remarks: str = Field(
        min_length=3,
        max_length=1000,
    )
class ClaimAssessmentResponse(BaseModel):
    claim_id: int
    risk_score: float
    risk_level: str
    model_type: str
    explanation: str