"""Mandatory channel subscription via getChatMember (with a short cache)."""
import logging
import time

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Channel

log = logging.getLogger(__name__)
_OK = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
_cache: dict[int, float] = {}  # user_id -> verified_at
CACHE_TTL = 60


async def active_channels(s: AsyncSession) -> list[Channel]:
    return list(await s.scalars(select(Channel).where(Channel.is_active.is_(True)).order_by(Channel.id)))


def _chat(chat_id: str) -> int | str:
    return int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id


async def is_member(bot: Bot, chat_id: str, user_id: int) -> bool | None:
    """True/False, or None when the bot cannot check (misconfigured channel)."""
    try:
        m = await bot.get_chat_member(_chat(chat_id), user_id)
    except TelegramAPIError as e:
        log.warning("Subscription check failed for %s: %s (is the bot admin there?)", chat_id, e)
        return None
    if m.status == ChatMemberStatus.RESTRICTED:
        return bool(getattr(m, "is_member", False))
    return m.status in _OK


async def missing_channels(bot: Bot, s: AsyncSession, user_id: int, use_cache: bool = True) -> list[Channel]:
    if use_cache and time.monotonic() - _cache.get(user_id, 0) < CACHE_TTL:
        return []
    missing = [ch for ch in await active_channels(s) if await is_member(bot, ch.chat_id, user_id) is False]
    if missing:
        _cache.pop(user_id, None)
    else:
        _cache[user_id] = time.monotonic()
    return missing


def reset_cache() -> None:
    _cache.clear()


async def bot_can_check(bot: Bot, chat_id: str) -> tuple[bool, str]:
    """Verify the bot is an admin in the channel; returns (ok, title)."""
    try:
        chat = await bot.get_chat(_chat(chat_id))
        me = await bot.get_chat_member(chat.id, bot.id)
        return me.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR), chat.title or chat_id
    except TelegramAPIError as e:
        return False, str(e)
