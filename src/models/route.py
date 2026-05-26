from __future__ import annotations

from datetime import date, time

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

# Max route duration in seconds: 2h window minus 20min loading
ROUTE_MAX_SECONDS: int = (2 * 60 * 60) - (20 * 60)  # 6000s = 100 minutes


class RouteStop(Base):
    """
    A single stop on a route, in a specific position.

    This is the join between Route and Order. Position is 0-indexed;
    position 0 and the last position are always the store address
    (automatically added when a route is created).

    is_flagged is set True when the optimiser calculates the stop
    cannot be completed within the route's 2h window.
    """

    __tablename__ = "route_stops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    route_id: Mapped[int] = mapped_column(ForeignKey("routes.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))

    position: Mapped[int] = mapped_column(Integer)   # sort order within route
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False)  # ⚠ overflow

    # Relationships
    route: Mapped[Route] = relationship("Route", back_populates="stops")
    order: Mapped[Order] = relationship(  # type: ignore[name-defined]
        "Order", back_populates="route_stops"
    )

    def __repr__(self) -> str:
        return f"<RouteStop route={self.route_id} pos={self.position}>"


class Route(Base):
    """
    A single driver's route for a given store, date and time slot.

    slot_start / slot_end define the delivery window (e.g. 08:00–10:00).
    route_index is the number of this route within that slot (1, 2, 3 …).

    is_locked means the route is finalised and visible to drivers.
    A locked route cannot be modified.
    """

    __tablename__ = "routes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    date: Mapped[date] = mapped_column(Date)
    slot_start: Mapped[time] = mapped_column(Time)
    slot_end: Mapped[time] = mapped_column(Time)
    route_index: Mapped[int] = mapped_column(Integer)  # 1-based

    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)

    # QR code payload — built from store/date/slot/index, stored for quick lookup
    qr_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)

    # Relationships
    store: Mapped[Store] = relationship("Store", back_populates="routes")
    stops: Mapped[list[RouteStop]] = relationship(
        "RouteStop",
        back_populates="route",
        order_by="RouteStop.position",
        cascade="all, delete-orphan",
    )

    @property
    def slot_label(self) -> str:
        return f"{self.slot_start.strftime('%H%M')}-{self.slot_end.strftime('%H%M')}"

    @property
    def estimated_total_seconds(self) -> int:
        """
        Sum of estimated stop durations for all non-store stops.
        Does not include drive time (that requires the optimiser).
        """
        return sum(
            stop.order.estimated_stop_seconds
            for stop in self.stops
            # skip the first and last stop which are the store
            if stop.position not in (0, len(self.stops) - 1)
        )

    @property
    def is_over_capacity(self) -> bool:
        return self.estimated_total_seconds > ROUTE_MAX_SECONDS

    @staticmethod
    def build_qr_key(store_id: int, date: date, slot_start: time, slot_end: time, index: int) -> str:
        date_str = date.strftime("%d-%m-%Y")
        slot_str = f"{slot_start.strftime('%H%M')}-{slot_end.strftime('%H%M')}"
        return f"{store_id}x{date_str}x{slot_str}x{index}"

    def __repr__(self) -> str:
        return f"<Route store={self.store_id} {self.date} {self.slot_label} #{self.route_index}>"
