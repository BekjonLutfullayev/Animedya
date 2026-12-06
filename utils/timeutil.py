from datetime import datetime, timezone


def now() -> datetime:
    """Naive UTC now (stored the same way in SQLite and PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
