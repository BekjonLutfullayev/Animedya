from datetime import timedelta

from aiogram.types import User as TgUser
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import AdminLog, Anime, AnimeType, Episode, Favorite, Payment, PaymentStatus, User, WatchHistory
from utils.timeutil import now


async def get_or_create(s: AsyncSession, tg: TgUser) -> User:
    user = await s.get(User, tg.id)
    t = now()
    if user is None:
        user = User(id=tg.id, username=tg.username, first_name=(tg.first_name or "")[:128], last_active_at=t)
        s.add(user)
    else:
        user.username, user.first_name = tg.username, (tg.first_name or "")[:128]
        user.last_active_at, user.is_blocked = t, False
    await s.commit()
    return user


async def get_user(s: AsyncSession, user_id: int) -> User | None:
    return await s.get(User, user_id)


async def profile_counts(s: AsyncSession, user_id: int) -> tuple[int, int]:
    watched = await s.scalar(select(func.count(WatchHistory.id)).where(WatchHistory.user_id == user_id))
    favs = await s.scalar(select(func.count(Favorite.id)).where(Favorite.user_id == user_id))
    return watched or 0, favs or 0


async def all_user_ids(s: AsyncSession) -> list[int]:
    return list(await s.scalars(select(User.id).where(User.is_blocked.is_(False))))


async def mark_blocked(s: AsyncSession, user_id: int) -> None:
    await s.execute(update(User).where(User.id == user_id).values(is_blocked=True))
    await s.commit()


async def log_admin(s: AsyncSession, admin_id: int, action: str, details: str = "") -> None:
    s.add(AdminLog(admin_id=admin_id, action=action, details=details[:2000]))
    await s.commit()


async def stats(s: AsyncSession) -> dict[str, int]:
    t = now()
    c = lambda q: s.scalar(q)  # noqa: E731
    return {
        "users": await c(select(func.count(User.id))) or 0,
        "active": await c(select(func.count(User.id)).where(User.last_active_at >= t - timedelta(days=7),
                                                             User.is_blocked.is_(False))) or 0,
        "normal": await c(select(func.count(Anime.id)).where(Anime.type == AnimeType.NORMAL)) or 0,
        "premium_anime": await c(select(func.count(Anime.id)).where(Anime.type == AnimeType.PREMIUM)) or 0,
        "episodes": await c(select(func.count(Episode.id))) or 0,
        "premium_users": await c(select(func.count(User.id)).where(User.premium_until > t)) or 0,
        "pending": await c(select(func.count(Payment.id)).where(Payment.status == PaymentStatus.PENDING)) or 0,
        "approved": await c(select(func.count(Payment.id)).where(Payment.status == PaymentStatus.APPROVED)) or 0,
        "revenue": await c(select(func.coalesce(func.sum(Payment.amount), 0))
                           .where(Payment.status == PaymentStatus.APPROVED)) or 0,
    }
