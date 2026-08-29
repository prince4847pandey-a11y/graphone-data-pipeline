from datetime import datetime, timedelta, timezone
from typing import Optional

import dateparser


def parse_date(value: str) -> Optional[datetime]:
    """
    Parse absolute and relative dates into timezone-aware UTC datetime.
    Examples:
    - 2 hours ago
    - Aug 29, 2026
    - 2026-08-29T10:30:00Z
    """

    if not value:
        return None

    parsed = dateparser.parse(
        value,
        settings={
            "RETURN_AS_TIMEZONE_AWARE": True,
            "TIMEZONE": "UTC",
            "TO_TIMEZONE": "UTC",
            "PREFER_DATES_FROM": "past",
        },
    )

    return parsed


def is_within_last_24_hours(
    published_at: Optional[datetime],
) -> bool:
    """Return True only for records published in the last 24 hours."""

    if not published_at:
        return False

    now = datetime.now(timezone.utc)

    if published_at.tzinfo is None:
        published_at = published_at.replace(
            tzinfo=timezone.utc
        )

    return now - published_at <= timedelta(hours=24)