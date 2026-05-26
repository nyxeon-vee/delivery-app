from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class DriveTime(Base):
    """
    Cached drive time between two coordinate pairs.

    Keyed on origin and destination lat/lng rounded to 5 decimal places
    (~1 metre precision) so nearby-but-not-identical coordinates still hit
    the cache. The rounding happens in the service layer before lookup.

    duration_seconds is the Google Maps estimate with no traffic model
    (departure_time not set) — good enough for planning same-area routes.
    Refresh by deleting the row and letting the service repopulate it.
    """

    __tablename__ = "drive_times"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    origin_lat: Mapped[float] = mapped_column(Float)
    origin_lng: Mapped[float] = mapped_column(Float)
    dest_lat: Mapped[float] = mapped_column(Float)
    dest_lng: Mapped[float] = mapped_column(Float)

    duration_seconds: Mapped[int] = mapped_column(Integer)
    distance_metres: Mapped[int] = mapped_column(Integer)

    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("origin_lat", "origin_lng", "dest_lat", "dest_lng",
                         name="uq_drive_time_pair"),
    )

    def __repr__(self) -> str:
        return (
            f"<DriveTime ({self.origin_lat},{self.origin_lng}) → "
            f"({self.dest_lat},{self.dest_lng}) {self.duration_seconds}s>"
        )
