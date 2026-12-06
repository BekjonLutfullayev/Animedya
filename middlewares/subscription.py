"""Blocks protected routers until the user is subscribed to all active channels."""
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from database.database import get_setting
from keyboards.main import subscription_kb
from services.subscription_service import missing_channels
from utils.helpers import is_admin

SUB_TEXT = ("🔒 <b>ANIMEDYA — obuna talab qilinadi</b>\n\n"
            "Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling, so'ng "
            "<b>✅ OBUNANI TEKSHIRISH</b> tugmasini bosing.\n\n"
            "<i>📸 Instagram sahifamizni ham kuzatib boring — u avtomatik tekshirilmaydi.</i>")


async def send_subscription_screen(event: Message | CallbackQuery, session, channels) -> None:
    insta = await get_setting(session, "instagram_url")
    markup = subscription_kb(channels, insta)
    msg = event.message if isinstance(event, CallbackQuery) else event
    if isinstance(event, CallbackQuery):
        await event.answer("❗ Avval kanallarga obuna bo'ling", show_alert=True)
    await msg.answer(SUB_TEXT, reply_markup=markup)


class SubscriptionMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user = data.get("event_from_user")
        if not user or is_admin(user.id):
            return await handler(event, data)
        bot: Bot = data["bot"]
        session = data["session"]
        missing = await missing_channels(bot, session, user.id)
        if missing:
            await send_subscription_screen(event, session, missing)
            return None
        return await handler(event, data)
