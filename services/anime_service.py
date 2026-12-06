from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Anime, AnimeType, Episode, Favorite, WatchHistory
from utils.timeutil import now

PAGE_SIZE = 8
EP_PAGE = 25

EDITABLE = {"title": 255, "code": 32, "description": 3000, "genre": 255, "year": 0, "total_episodes": 0}


async def by_code(s: AsyncSession, code: str) -> Anime | None:
    return await s.scalar(select(Anime).where(func.lower(Anime.code) == code.strip().lower()))


async def get(s: AsyncSession, anime_id: int) -> Anime | None:
    return await s.get(Anime, anime_id)


async def search(s: AsyncSession, query: str, page: int = 0) -> tuple[list[Anime], int]:
    q = query.strip()[:64].replace("%", "").replace("_", r"\_")
    cond = (Anime.is_published.is_(True),
            or_(Anime.title.ilike(f"%{q}%", escape="\\"), func.lower(Anime.code) == query.strip().lower()))
    total = await s.scalar(select(func.count(Anime.id)).where(*cond)) or 0
    rows = await s.scalars(select(Anime).where(*cond).order_by(Anime.title)
                           .offset(page * PAGE_SIZE).limit(PAGE_SIZE))
    return list(rows), total


async def list_anime(s: AsyncSession, page: int = 0, published_only: bool = True) -> tuple[list[Anime], int]:
    cond = (Anime.is_published.is_(True),) if published_only else ()
    total = await s.scalar(select(func.count(Anime.id)).where(*cond)) or 0
    rows = await s.scalars(select(Anime).where(*cond).order_by(Anime.created_at.desc())
                           .offset(page * PAGE_SIZE).limit(PAGE_SIZE))
    return list(rows), total


async def create(s: AsyncSession, **data) -> Anime | None:
    anime = Anime(**data)
    s.add(anime)
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        return None
    return anime


async def update_field(s: AsyncSession, anime: Anime, field: str, value) -> bool:
    setattr(anime, field, value)
    anime.updated_at = now()
    try:
        await s.commit()
        return True
    except IntegrityError:
        await s.rollback()
        return False


async def delete_anime(s: AsyncSession, anime_id: int) -> bool:
    # explicit child cleanup keeps it portable even if FK cascades are disabled
    await s.execute(delete(WatchHistory).where(WatchHistory.anime_id == anime_id))
    await s.execute(delete(Favorite).where(Favorite.anime_id == anime_id))
    await s.execute(delete(Episode).where(Episode.anime_id == anime_id))
    res = await s.execute(delete(Anime).where(Anime.id == anime_id))
    await s.commit()
    return res.rowcount > 0


async def add_view(s: AsyncSession, anime_id: int) -> None:
    await s.execute(update(Anime).where(Anime.id == anime_id).values(views=Anime.views + 1))
    await s.commit()


# ---------- episodes ----------
async def episode_count(s: AsyncSession, anime_id: int) -> int:
    return await s.scalar(select(func.count(Episode.id)).where(Episode.anime_id == anime_id)) or 0


async def episodes_page(s: AsyncSession, anime_id: int, page: int) -> tuple[list[Episode], int]:
    total = await episode_count(s, anime_id)
    rows = await s.scalars(select(Episode).where(Episode.anime_id == anime_id).order_by(Episode.number)
                           .offset(page * EP_PAGE).limit(EP_PAGE))
    return list(rows), total


async def get_episode(s: AsyncSession, episode_id: int) -> Episode | None:
    return await s.get(Episode, episode_id)


async def neighbor(s: AsyncSession, ep: Episode, step: int) -> Episode | None:
    cmp = Episode.number > ep.number if step > 0 else Episode.number < ep.number
    order = Episode.number.asc() if step > 0 else Episode.number.desc()
    return await s.scalar(select(Episode).where(Episode.anime_id == ep.anime_id, cmp).order_by(order).limit(1))


async def next_number(s: AsyncSession, anime_id: int) -> int:
    return (await s.scalar(select(func.max(Episode.number)).where(Episode.anime_id == anime_id)) or 0) + 1


async def add_episode(s: AsyncSession, anime_id: int, number: int, file_id: str, file_type: str,
                      title: str | None, storage_message_id: int | None = None) -> Episode | None:
    ep = Episode(anime_id=anime_id, number=number, file_id=file_id, file_type=file_type,
                 title=title, storage_message_id=storage_message_id)
    s.add(ep)
    try:
        await s.flush()
        anime = await s.get(Anime, anime_id)
        cnt = await episode_count(s, anime_id)
        if anime and anime.total_episodes < cnt:
            anime.total_episodes = cnt
        await s.commit()
        return ep
    except IntegrityError:
        await s.rollback()
        return None


async def delete_episode(s: AsyncSession, episode_id: int) -> bool:
    await s.execute(delete(WatchHistory).where(WatchHistory.episode_id == episode_id))
    res = await s.execute(delete(Episode).where(Episode.id == episode_id))
    await s.commit()
    return res.rowcount > 0


async def record_watch(s: AsyncSession, user_id: int, ep: Episode) -> None:
    row = await s.scalar(select(WatchHistory).where(WatchHistory.user_id == user_id,
                                                    WatchHistory.episode_id == ep.id))
    if row:
        row.watched_at = now()
    else:
        s.add(WatchHistory(user_id=user_id, anime_id=ep.anime_id, episode_id=ep.id))
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()


# ---------- favorites ----------
async def is_favorite(s: AsyncSession, user_id: int, anime_id: int) -> bool:
    return bool(await s.scalar(select(Favorite.id).where(Favorite.user_id == user_id, Favorite.anime_id == anime_id)))


async def toggle_favorite(s: AsyncSession, user_id: int, anime_id: int) -> bool:
    """Returns True if now in favorites."""
    if await is_favorite(s, user_id, anime_id):
        await s.execute(delete(Favorite).where(Favorite.user_id == user_id, Favorite.anime_id == anime_id))
        await s.commit()
        return False
    s.add(Favorite(user_id=user_id, anime_id=anime_id))
    try:
        await s.commit()
    except IntegrityError:  # double click race
        await s.rollback()
    return True


async def favorites_page(s: AsyncSession, user_id: int, page: int) -> tuple[list[Anime], int]:
    total = await s.scalar(select(func.count(Favorite.id)).where(Favorite.user_id == user_id)) or 0
    rows = await s.scalars(select(Anime).join(Favorite, Favorite.anime_id == Anime.id)
                           .where(Favorite.user_id == user_id).order_by(Favorite.created_at.desc())
                           .offset(page * PAGE_SIZE).limit(PAGE_SIZE))
    return list(rows), total


def type_label(t: AnimeType) -> str:
    return "💎 PREMIUM" if t == AnimeType.PREMIUM else "🆓 ODDIY"
