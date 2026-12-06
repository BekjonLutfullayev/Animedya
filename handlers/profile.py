from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton as B
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from keyboards.callbacks import Nav
from keyboards.main import home_btn, kb
from services.user_service import profile_counts
from utils.helpers import show
from utils.texts import profile_text

router = Router(name="profile")


@router.callback_query(Nav.filter(F.to == "profile"))
async def profile(cb: CallbackQuery, session: AsyncSession, db_user: User):
    watched, favs = await profile_counts(session, db_user.id)
    rows = [[B(text="❤️ SEVIMLILAR", callback_data=Nav(to="favs").pack())]]
    if not db_user.is_premium:
        rows.append([B(text="💎 PREMIUM OLISH", callback_data=Nav(to="premium").pack())])
    rows.append([home_btn()])
    await show(cb, profile_text(db_user, watched, favs), kb(*rows))
    await cb.answer()
