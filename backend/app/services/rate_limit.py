"""Database-backed rate limiting (no Redis). Uses its OWN short transactions so that a failed
attempt is still recorded when the request's transaction rolls back. Under heavy concurrency the
limit can be exceeded by a few requests; that is acceptable for brute-force protection."""

from datetime import timedelta

from sqlalchemy import delete, func, select

from app.core.errors import RateLimitedError
from app.core.time import utcnow
from app.db.session import get_sessionmaker
from app.models.auth import RateLimitEvent


def check(key: str, limit: int, window: timedelta) -> None:
    now = utcnow()
    with get_sessionmaker()() as s:
        count, oldest = s.execute(
            select(func.count(), func.min(RateLimitEvent.created_at)).where(
                RateLimitEvent.key == key, RateLimitEvent.created_at > now - window
            )
        ).one()
    if count >= limit:
        retry = max(1, int((oldest + window - now).total_seconds()))
        raise RateLimitedError("Too many attempts. Please try again later.", retry_after=retry)


def hit(key: str) -> None:
    with get_sessionmaker()() as s:
        s.add(RateLimitEvent(key=key))
        s.execute(  # opportunistic cleanup keeps the table small
            delete(RateLimitEvent).where(RateLimitEvent.created_at < utcnow() - timedelta(days=1))
        )
        s.commit()


def reset(key: str) -> None:
    with get_sessionmaker()() as s:
        s.execute(delete(RateLimitEvent).where(RateLimitEvent.key == key))
        s.commit()
