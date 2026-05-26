from __future__ import annotations

from sqlalchemy import Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    barcode: Mapped[int] = mapped_column(Integer, unique=True)
    weight: Mapped[float] = mapped_column(Float)  # kg

    # Relationships
    order_lines: Mapped[list[OrderLine]] = relationship(  # type: ignore[name-defined]
        "OrderLine", back_populates="product"
    )

    def __repr__(self) -> str:
        return f"<Product {self.name} ({self.barcode})>"
