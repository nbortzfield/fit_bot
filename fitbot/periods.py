"""Leaderboard periods (week / month / year) in the server's local time zone.

Weeks run Monday 00:00 to the next Monday 00:00. A fit belongs to the period
it was posted in, no matter when it was rated.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

KINDS = ("week", "month", "year")
KIND_TITLES = {"week": "Weekly", "month": "Monthly", "year": "Yearly"}


@dataclass(frozen=True)
class Period:
    kind: str
    start: datetime  # inclusive, timezone-aware
    end: datetime  # exclusive, timezone-aware

    @property
    def start_ts(self) -> int:
        return int(self.start.timestamp())

    @property
    def end_ts(self) -> int:
        return int(self.end.timestamp())

    @property
    def key(self) -> str:
        """Stable id used to remember which boards were already posted."""
        if self.kind == "week":
            return self.start.date().isoformat()
        if self.kind == "month":
            return f"{self.start.year}-{self.start.month:02d}"
        return str(self.start.year)

    @property
    def label(self) -> str:
        if self.kind == "week":
            last_day = (self.end - timedelta(days=1)).date()
            return f"{_short(self.start.date())} – {_short(last_day)}, {last_day.year}"
        if self.kind == "month":
            return f"{self.start:%B %Y}"
        return str(self.start.year)


def _short(d: date) -> str:
    return f"{d:%b} {d.day}"


def _midnight(d: date, tz: ZoneInfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz)


def period_containing(kind: str, moment: datetime, tz: ZoneInfo) -> Period:
    d = moment.astimezone(tz).date()
    if kind == "week":
        start = d - timedelta(days=d.weekday())
        end = start + timedelta(days=7)
    elif kind == "month":
        start = d.replace(day=1)
        end = date(start.year + 1, 1, 1) if start.month == 12 else date(start.year, start.month + 1, 1)
    elif kind == "year":
        start = date(d.year, 1, 1)
        end = date(d.year + 1, 1, 1)
    else:
        raise ValueError(f"Unknown period kind: {kind}")
    return Period(kind, _midnight(start, tz), _midnight(end, tz))


def previous_period(kind: str, moment: datetime, tz: ZoneInfo) -> Period:
    current = period_containing(kind, moment, tz)
    day_before = current.start.date() - timedelta(days=1)
    return period_containing(kind, _midnight(day_before, tz), tz)


def year_of(ts: int, tz: ZoneInfo) -> int:
    return datetime.fromtimestamp(ts, tz).year
