"""Small shared helpers: time, formatting, safe messaging."""
import html
import logging
import re
from datetime import datetime, timedelta

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from config import settings
from utils.timeutil import now  # noqa: F401  (re-export)

log = logging.getLogger(__name__)
LINE = "━━━━━━━━━━━━━━━━━━"
CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def fmt_dt(dt: datetime | None, with_time: bool = True) -> str:
    if not dt:
        return "—"
    local = dt + timedelta(hours=settings.TIMEZONE_OFFSET_HOURS)
    return local.strftime("%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y")


def esc(text: str | None) -> str:
    return html.escape(text or "")


def money(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so'm"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


async def show(event: Message | CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None,
               photo: str | None = None) -> None:
    """Render a screen: edit in place when possible, otherwise replace the message."""
    if isinstance(event, Message):
        if photo:
            await event.answer_photo(photo, caption=text, reply_markup=kb)
        else:
            await event.answer(text, reply_markup=kb)
        return
    msg = event.message
    try:
        if photo and msg and msg.photo:
            from aiogram.types import InputMediaPhoto
            await msg.edit_media(InputMediaPhoto(media=photo, caption=text), reply_markup=kb)
            return
        if not photo and msg and msg.text:
            await msg.edit_text(text, reply_markup=kb)
            return
    except TelegramBadRequest as e:
        if "not modified" in str(e):
            return
    if msg:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        if photo:
            await msg.answer_photo(photo, caption=text, reply_markup=kb)
        else:
            await msg.answer(text, reply_markup=kb)
