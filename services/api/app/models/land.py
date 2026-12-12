from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class LandRecord(Base):
    __tablename__ = "land_records"

    id: Mapped[int] = mapped_column(primary_key=True)

    farmer_id: Mapped[int] = mapped_column(
        ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    survey_number: Mapped[str | None] = mapped_column(String(100))

    village: Mapped[str] = mapped_column(String(150), nullable=False)
    taluk: Mapped[str] = mapped_column(String(150), nullable=False)
    district: Mapped[str] = mapped_column(String(150), nullable=False)
    state: Mapped[str] = mapped_column(
        String(100),
        default="Karnataka",
        nullable=False,
    )

    area_acres: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    soil_type: Mapped[str | None] = mapped_column(String(100))
    irrigation_source: Mapped[str | None] = mapped_column(String(100))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
