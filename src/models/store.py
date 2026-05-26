from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # e.g. 420
    name: Mapped[str] = mapped_column(String(200))
    address_id: Mapped[int] = mapped_column(ForeignKey("addresses.id"))

    # Relationships
    address: Mapped[Address] = relationship(  # type: ignore[name-defined]
        "Address", back_populates="stores"
    )
    routes: Mapped[list[Route]] = relationship(  # type: ignore[name-defined]
        "Route", back_populates="store"
    )

    def __repr__(self) -> str:
        return f"<Store {self.id} {self.name}>"
