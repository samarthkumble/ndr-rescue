"""Booking rules for re-attempts: today to 3 days ahead, never Sunday, never a slot already over."""
from datetime import date, datetime, timedelta

from . import config
from .config import IST, SLOTS


def now_ist() -> datetime:
    return datetime.now(IST)


def problem(day: date, slot: str | None, now: datetime) -> str | None:
    """Why this visit cannot be booked: past | too_far | sunday | slot_over. None means it is fine."""
    today = now.date()
    if day < today:
        return "past"
    if day > today + timedelta(days=config.MAX_DAYS_AHEAD):
        return "too_far"
    if day.weekday() == 6:
        return "sunday"
    if day == today:
        open_slots = [s for s in SLOTS if now.hour < config.TODAY_CUTOFF[s]]
        if not open_slots or (slot and slot not in open_slots):
            return "slot_over"
    return None


def earliest(now: datetime, slot: str | None = None) -> tuple[date, str]:
    """The first visit we can still offer."""
    for i in range(config.MAX_DAYS_AHEAD + 1):
        for s in [slot] if slot else SLOTS:
            if problem(now.date() + timedelta(days=i), s, now) is None:
                return now.date() + timedelta(days=i), s


def next_ok(day: date, slot: str | None, now: datetime) -> date:
    """The closest day we can offer instead: later if possible, otherwise earlier."""
    today = now.date()
    options = [today + timedelta(days=i) for i in range(config.MAX_DAYS_AHEAD + 1)]
    options = [d for d in options if problem(d, slot, now) is None]
    later = [d for d in options if d > day]
    return later[0] if later else options[-1]
