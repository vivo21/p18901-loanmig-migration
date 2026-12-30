from __future__ import annotations

from .policies import READER_POLICIES


def fine_cents(reader_type: str, overdue_days: int) -> int:
    policy = READER_POLICIES[reader_type]
    return min(max(0, overdue_days) * policy["fine_per_day_cents"], policy["fine_cap_cents"])
