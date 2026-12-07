"""Injectable UTC clock; calendar views resolve the household timezone."""

from datetime import datetime, timezone


def current_time():
    """A dependency so tests can control the clock without depending on today."""
    return datetime.now(timezone.utc)
