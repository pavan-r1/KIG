from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

class Commodity(Base):
    __tablename__ = "commodities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )

    category: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    unit: Mapped[str] = mapped_column(
        String(30), default="quintal", nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
