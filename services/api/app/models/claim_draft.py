from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ClaimDraft(Base):
    __tablename__ = "claim_drafts"
    __table_args__ = (UniqueConstraint("farmer_id", name="uq_claim_drafts_farmer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    draft_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
