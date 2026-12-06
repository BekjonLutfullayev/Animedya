from aiogram import Bot, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from database.database import get_setting
from database.models import User
from handlers.start import open_deep_link_or_menu
from keyboards.callbacks import CheckSub
from keyboards.main import subscription_kb
from services.subscription_service import missing_channels

router = Router(name="subscription")


@router.callback_query(CheckSub.filter())
async def check_subscription(cb: CallbackQuery, session: AsyncSession, db_user: User, bot: Bot, state: FSMContext):
    missing = await missing_channels(bot, session, db_user.id, use_cache=False)
    if missing:
        await cb.answer(f"❌ Siz hali {len(missing)} ta kanalga obuna bo'lmagansiz!", show_alert=True)
        try:
            await cb.message.edit_reply_markup(
                reply_markup=subscription_kb(missing, await get_setting(session, "instagram_url")))
        except TelegramBadRequest:
            pass
        return
    await cb.answer("✅ Obuna tasdiqlandi! Xush kelibsiz!")
    try:
        await cb.message.delete()
    except TelegramBadRequest:
        pass
    await open_deep_link_or_menu(cb.message, session, db_user, state)
