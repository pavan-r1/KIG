from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

class MarketPrice(Base):
    __tablename__ = "market_prices"

    __table_args__ = (
        UniqueConstraint(
            "commodity_id",
            "market_id",
            "price_date",
            name="uq_market_price_commodity_market_date",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    commodity_id: Mapped[int] = mapped_column(
        ForeignKey("commodities.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    market_id: Mapped[int] = mapped_column(
        ForeignKey("mandi_markets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    price_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    min_price: Mapped[float] = mapped_column(Float, nullable=False)
    modal_price: Mapped[float] = mapped_column(Float, nullable=False)
    max_price: Mapped[float] = mapped_column(Float, nullable=False)

    price_unit: Mapped[str] = mapped_column(
        String(30), default="quintal", nullable=False
    )

    source: Mapped[str] = mapped_column(
        String(100), default="manual", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now().astimezone(),
        nullable=False,
    )
