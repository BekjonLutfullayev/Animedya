"""DB session injection, user upsert and anti-spam throttling."""
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import settings
from database.database import Session
from services import user_service
from utils.helpers import is_admin


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable[[TelegramObject, dict], Awaitable[Any]], event: TelegramObject,
                       data: dict[str, Any]) -> Any:
        async with Session() as session:
            data["session"] = session
            tg = data.get("event_from_user")
            if tg and not tg.is_bot:
                data["db_user"] = await user_service.get_or_create(session, tg)
            return await handler(event, data)


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self, rate: float | None = None):
        self.rate = rate or settings.THROTTLE_SECONDS
        self._last: dict[int, float] = {}
        self._warned: dict[int, float] = {}

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user = data.get("event_from_user")
        if not user or is_admin(user.id):
            return await handler(event, data)
        t = time.monotonic()
        if t - self._last.get(user.id, 0) < self.rate:
            if isinstance(event, CallbackQuery):
                await event.answer("⏳ Biroz sekinroq...", show_alert=False)
            elif isinstance(event, Message) and t - self._warned.get(user.id, 0) > 5:
                self._warned[user.id] = t
                await event.answer("⏳ Iltimos, juda tez yozmang.")
            return None
        self._last[user.id] = t
        if len(self._last) > 50_000:  # keep memory bounded
            self._last = {k: v for k, v in self._last.items() if t - v < 60}
            self._warned.clear()
        return await handler(event, data)
