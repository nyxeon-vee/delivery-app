from __future__ import annotations

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Address(Base):
    """
    A physical delivery address.

    `premise` is whatever identifies the property on the street — could be
    a number ("42"), a flat ("Flat 3B"), or a name ("Henryson"). It is
    always present; for named properties with no number it holds the name.

    Coordinates are cached here so we only call the external API once per
    address. If coordinates_park or coordinates_door are None the cache is
    cold and the coordinates service should be called to populate them.

    average_time_parked_per_crate is updated after every completed delivery
    so route time estimates improve over time.
    """

    __tablename__ = "addresses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    premise: Mapped[str] = mapped_column(String(100))  # "42", "Flat 3B", "Henryson"
    street: Mapped[str] = mapped_column(String(200))
    postcode: Mapped[str] = mapped_column(String(10))

    # Cached coordinates — null until first lookup
    park_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    park_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    door_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    door_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Seconds per crate — updated from real delivery data over time
    average_time_parked_per_crate: Mapped[int] = mapped_column(Integer, default=40)

    # Freeform notes visible to drivers e.g. "ring bell twice", "no stairs"
    notes: Mapped[str] = mapped_column(Text, default="")  # newline-separated

    # Relationships
    orders: Mapped[list[Order]] = relationship(  # type: ignore[name-defined]
        "Order", back_populates="address"
    )
    stores: Mapped[list[Store]] = relationship(  # type: ignore[name-defined]
        "Store", back_populates="address"
    )

    @property
    def coordinates_park(self) -> tuple[float, float] | None:
        if self.park_lat is not None and self.park_lng is not None:
            return (self.park_lat, self.park_lng)
        return None

    @property
    def coordinates_door(self) -> tuple[float, float] | None:
        if self.door_lat is not None and self.door_lng is not None:
            return (self.door_lat, self.door_lng)
        return None

    @property
    def geocode_query(self) -> str:
        """
        The string to send to the coordinate API.
        Combines premise + postcode, which is enough for Google to resolve
        both numbered addresses ("42 G2 2BB") and named ones ("Henryson KY12 0XX").
        """
        return f"{self.premise} {self.postcode}"

    @property
    def full(self) -> str:
        """Human-readable single-line address."""
        return f"{self.premise} {self.street}, {self.postcode}"

    def __repr__(self) -> str:
        return f"<Address {self.full}>"
