"""Tenant time zone helpers.

Every "today", day, week, month, hour and day-of-week figure is expressed in the
tenant's time zone (Tenant.timezone, default UTC), so the live snapshot,
dashboards, reports, trends, heatmaps and scheduled reports agree on where a day
starts.

Bucket expressions return the *instant* at which the local bucket starts
(timestamptz on Postgres), so a key such as 2026-03-23T00:00:00+02:00 for a
Johannesburg tenant renders correctly in any client. Hour-of-day and
day-of-week are local integers.

SQLite (unit tests only) has no time zone database. There the conversion uses
the zone's UTC offset at the reference instant, which is exact for any range
that does not cross a daylight saving change.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import Integer, cast, func, literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Tenant


def zone(name: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


async def tenant_zone_name(session: AsyncSession, tenant_id: uuid.UUID) -> str:
    tenant = await session.get(Tenant, tenant_id)
    name = tenant.timezone if tenant and tenant.timezone else "UTC"
    try:
        ZoneInfo(name)
    except Exception:
        return "UTC"
    return name


def local_day_bounds(tz_name: str, now: Optional[datetime] = None) -> Tuple[datetime, datetime]:
    """UTC bounds of the tenant-local calendar day containing ``now``: [midnight, next midnight)."""
    tz = zone(tz_name)
    now = now or datetime.now(timezone.utc)
    local_date = now.astimezone(tz).date()
    start = datetime.combine(local_date, time.min, tzinfo=tz)
    end = datetime.combine(local_date + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def _sqlite_offset_minutes(tz_name: str, ref: Optional[datetime]) -> int:
    ref = ref or datetime.now(timezone.utc)
    off = zone(tz_name).utcoffset(ref.astimezone(timezone.utc).replace(tzinfo=None)) or timedelta(0)
    return int(off.total_seconds() // 60)


class LocalTime:
    """Builds tenant-local SQL expressions over a timestamptz column."""

    def __init__(self, dialect: str, tz_name: str, ref: Optional[datetime] = None):
        self.dialect = dialect
        self.tz_name = tz_name or "UTC"
        self._offset = _sqlite_offset_minutes(self.tz_name, ref)

    # -- local wall-clock value -------------------------------------------------
    def wall(self, col: Any) -> Any:
        if self.dialect == "postgresql":
            return func.timezone(self.tz_name, col)
        return func.datetime(col, f"{self._offset:+d} minutes")

    def _to_instant(self, local_expr: Any) -> Any:
        if self.dialect == "postgresql":
            return func.timezone(self.tz_name, local_expr)
        return local_expr

    # -- buckets ---------------------------------------------------------------
    def bucket(self, col: Any, unit: str) -> Any:
        """Start of the local bucket containing ``col``. unit: 30min, hour, day, week, month."""
        unit = (unit or "hour").lower()
        w = self.wall(col)
        if self.dialect == "postgresql":
            if unit == "30min":
                minute = cast(func.extract("minute", w), Integer)
                slot = cast(minute / 30, Integer) * 30
                local = func.date_trunc("hour", w) + func.make_interval(0, 0, 0, 0, 0, slot, 0)
            else:
                local = func.date_trunc(unit if unit in ("hour", "day", "week", "month") else "hour", w)
            return self._to_instant(local)
        # SQLite: labels in local wall-clock time.
        if unit == "30min":
            minute = cast(func.strftime("%M", w), Integer)
            return func.strftime("%Y-%m-%dT%H:", w) + func.printf("%02d", (minute / 30) * 30) + literal(":00")
        if unit == "hour":
            return func.strftime("%Y-%m-%dT%H:00:00", w)
        if unit == "day":
            return func.strftime("%Y-%m-%d", w)
        if unit == "week":
            return func.strftime("%G-W%V", w)
        return func.strftime("%Y-%m", w)

    def hour_of_day(self, col: Any) -> Any:
        w = self.wall(col)
        if self.dialect == "postgresql":
            return cast(func.extract("hour", w), Integer)
        return cast(func.strftime("%H", w), Integer)

    def day_of_week(self, col: Any) -> Any:
        """0 = Sunday ... 6 = Saturday, local."""
        w = self.wall(col)
        if self.dialect == "postgresql":
            return cast(func.extract("dow", w), Integer)
        return cast(func.strftime("%w", w), Integer)
