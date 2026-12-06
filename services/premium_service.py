import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from utils.timeutil import now

log = logging.getLogger(__name__)


def extend(user: User, days: int) -> None:
    """Add days on top of an active premium, or start from now."""
    base = user.premium_until if user.is_premium else now()
    user.premium_until = base + timedelta(days=days)


async def grant(s: AsyncSession, user_id: int, days: int) -> User | None:
    user = await s.get(User, user_id)
    if not user or days <= 0:
        return None
    extend(user, days)
    await s.commit()
    return user


async def revoke(s: AsyncSession, user_id: int) -> User | None:
    user = await s.get(User, user_id)
    if not user:
        return None
    user.premium_until = None
    await s.commit()
    return user


async def expire_premiums(s: AsyncSession) -> list[int]:
    """Clear expired premium and return affected user IDs (to notify)."""
    users = list(await s.scalars(select(User).where(User.premium_until.is_not(None), User.premium_until <= now())))
    for u in users:
        u.premium_until = None
    if users:
        await s.commit()
        log.info("Expired premium for %d users", len(users))
    return [u.id for u in users]
