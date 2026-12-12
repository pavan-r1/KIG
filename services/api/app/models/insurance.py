from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Float,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"

    id: Mapped[int] = mapped_column(primary_key=True)

    claim_number: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )

    farmer_id: Mapped[int] = mapped_column(
        ForeignKey("farmer_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    crop_id: Mapped[int] = mapped_column(
        ForeignKey("crop_records.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    policy_number: Mapped[str | None] = mapped_column(String(100))
    insurance_provider: Mapped[str | None] = mapped_column(String(150))

    incident_type: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    incident_description: Mapped[str | None] = mapped_column(Text)

    estimated_loss_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2)
    )

    status: Mapped[str] = mapped_column(
        String(30), default="submitted", nullable=False, index=True
    )

    ai_risk_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2)
    )

    ai_assessment_summary: Mapped[str | None] = mapped_column(Text)

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ClaimDocument(Base):
    __tablename__ = "claim_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(
        ForeignKey("insurance_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    document_type: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    mime_type: Mapped[str | None] = mapped_column(String(100))
    upload_latitude: Mapped[float | None] = mapped_column(Float)
    upload_longitude: Mapped[float | None] = mapped_column(Float)
    upload_gps_accuracy_meters: Mapped[float | None] = mapped_column(Float)
    upload_location_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    upload_location_source: Mapped[str | None] = mapped_column(String(30))
    upload_location_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Officer verification fields
    verification_status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False
    )
    verification_remarks: Mapped[str | None] = mapped_column(String(1000))
    verified_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )



class ClaimStatusHistory(Base):
    __tablename__ = "claim_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)

    claim_id: Mapped[int] = mapped_column(
        ForeignKey("insurance_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    previous_status: Mapped[str | None] = mapped_column(String(30))

    new_status: Mapped[str] = mapped_column(
        String(30), nullable=False
    )

    changed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    remarks: Mapped[str | None] = mapped_column(Text)

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
