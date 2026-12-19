from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Annotated, Any, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BeforeValidator

UTC_TZ = timezone.utc
try:
    IST_TZ = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC_TZ)


def ist_now() -> datetime:
    """Return the current timezone-aware Asia/Kolkata (IST) datetime."""
    return datetime.now(IST_TZ)


def ensure_utc(value: Any) -> Optional[datetime]:
    """Normalize a datetime, date, or ISO-8601 string into a timezone-aware UTC datetime.

    MongoDB/Motor returns naive datetime objects that represent UTC instants.
    Attaching timezone.utc ensures JSON responses always carry an explicit UTC offset
    and prevents naive-vs-aware TypeError crashes when sorting or comparing timestamps.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC_TZ)
        return value.astimezone(UTC_TZ)
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=UTC_TZ)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        elif raw.endswith(" UTC"):
            raw = raw[:-4].strip() + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            try:
                parsed_date = date.fromisoformat(raw[:10]) if _DATE_ONLY_RE.match(raw[:10]) else None
            except ValueError:
                parsed_date = None
            if parsed_date is None:
                return None
            return datetime.combine(parsed_date, time.min, tzinfo=UTC_TZ)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC_TZ)
        return parsed.astimezone(UTC_TZ)
    return None


def _coerce_utc_datetime(value: Any) -> datetime:
    dt = ensure_utc(value)
    if dt is None:
        raise ValueError(f"Invalid datetime value: {value!r}")
    return dt


UTCDateTime = Annotated[datetime, BeforeValidator(_coerce_utc_datetime)]


def to_ist(value: Any) -> Optional[datetime]:
    """Convert any UTC/aware datetime or ISO timestamp into Asia/Kolkata (IST, UTC+05:30)."""
    dt = ensure_utc(value)
    if dt is None:
        return None
    return dt.astimezone(IST_TZ)


def to_ist_date(value: Any) -> Optional[date]:
    """Return the calendar date in Asia/Kolkata without shifting date-only YYYY-MM-DD strings."""
    if value is None:
        return None
    if isinstance(value, str) and _DATE_ONLY_RE.match(value.strip()):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    ist_dt = to_ist(value)
    return ist_dt.date() if ist_dt is not None else None


def format_ist_datetime(
    value: Any,
    fmt: str = "%d %b %Y, %I:%M:%S %p IST",
    fallback: str = "N/A",
) -> str:
    """Format a UTC timestamp in Asia/Kolkata (IST)."""
    if value is None:
        return fallback
    if isinstance(value, str) and _DATE_ONLY_RE.match(value.strip()):
        try:
            return date.fromisoformat(value.strip()).strftime("%d %b %Y")
        except ValueError:
            return fallback
    ist_dt = to_ist(value)
    if ist_dt is None:
        return fallback
    return ist_dt.strftime(fmt)


def format_ist_date(
    value: Any,
    fmt: str = "%d %b %Y",
    fallback: str = "N/A",
) -> str:
    """Format a UTC timestamp or YYYY-MM-DD string as a calendar date in Asia/Kolkata (IST)."""
    d = to_ist_date(value)
    if d is None:
        return fallback
    return d.strftime(fmt)
