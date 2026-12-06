"""Async engine, session factory and initialization/seeding."""
import logging

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import settings
from database.models import Base, Channel, Setting, SubscriptionPlan

log = logging.getLogger(__name__)

IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args={} if IS_SQLITE else {"ssl": True},
    pool_pre_ping=not IS_SQLITE,
    **(
        {}
        if IS_SQLITE
        else {
            "pool_size": 3,
            "max_overflow": 2,
            "pool_recycle": 300,
        }
    ),
)
Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

if IS_SQLITE:
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

DEFAULT_PLANS = [
    {"code": "weekly", "name": "HAFTALIK PREMIUM", "price": 5000, "days": 7},
    {"code": "monthly", "name": "OYLIK PREMIUM", "price": 15000, "days": 30},
]


async def init_db(create_tables: bool = True) -> None:
    """Create tables (local/dev) and seed default data. Safe to run repeatedly."""
    if create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    async with Session() as s:
        for p in DEFAULT_PLANS:
            if not await s.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == p["code"])):
                s.add(SubscriptionPlan(**p))
        if not await s.scalar(select(Channel.id).limit(1)):
            for cid, url in ((settings.CHANNEL_1, settings.CHANNEL_1_URL), (settings.CHANNEL_2, settings.CHANNEL_2_URL)):
                if cid:
                    url = url or (f"https://t.me/{cid.lstrip('@')}" if cid.startswith("@") else "")
                    s.add(Channel(chat_id=cid, title=cid, url=url))
        defaults = {"instagram_url": settings.INSTAGRAM_URL, "payment_card": settings.PAYMENT_CARD,
                    "payment_holder": settings.PAYMENT_HOLDER, "payment_note": settings.PAYMENT_NOTE}
        for k, v in defaults.items():
            if not await s.get(Setting, k):
                s.add(Setting(key=k, value=v or ""))
        await s.commit()
    log.info("Database ready (%s)", "SQLite" if IS_SQLITE else "PostgreSQL/other")


async def get_setting(s: AsyncSession, key: str, default: str = "") -> str:
    row = await s.get(Setting, key)
    return row.value if row and row.value else default


async def set_setting(s: AsyncSession, key: str, value: str) -> None:
    row = await s.get(Setting, key)
    if row:
        row.value = value
    else:
        s.add(Setting(key=key, value=value))
    await s.commit()

