from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class CropSeason(Base):
    __tablename__ = "crop_seasons"

    __table_args__ = (
        UniqueConstraint("name", "year", name="uq_crop_season_name_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int] = mapped_column(nullable=False)

    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class CropRecord(Base):
    __tablename__ = "crop_records"

    id: Mapped[int] = mapped_column(primary_key=True)

    land_id: Mapped[int] = mapped_column(
        ForeignKey("land_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    season_id: Mapped[int | None] = mapped_column(
        ForeignKey("crop_seasons.id", ondelete="SET NULL"),
        nullable=True,
    )

    crop_name: Mapped[str] = mapped_column(String(150), nullable=False)
    crop_variety: Mapped[str | None] = mapped_column(String(150))

    sowing_date: Mapped[date | None] = mapped_column(Date)
    expected_harvest_date: Mapped[date | None] = mapped_column(Date)

    cultivated_area_acres: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="growing",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
