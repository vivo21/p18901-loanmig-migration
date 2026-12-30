from __future__ import annotations

from datetime import date, datetime


def _as_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def reservation_order_key(reserved_at: date | datetime | str, loan_id: int) -> tuple[date, int]:
    return _as_date(reserved_at), int(loan_id)
