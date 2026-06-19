from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    chain: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(200), unique=True)
    address: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    url: Mapped[str] = mapped_column(String(500))

    prices: Mapped[list["PriceSnapshot"]] = relationship(back_populates="store")


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    search_term: Mapped[str] = mapped_column(String(200))
    product_name: Mapped[str] = mapped_column(String(300))
    brand: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_url: Mapped[str] = mapped_column(Text)
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    store: Mapped["Store"] = relationship(back_populates="prices")
