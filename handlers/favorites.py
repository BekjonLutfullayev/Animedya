from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton as B
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from keyboards.anime import anime_list_kb
from keyboards.callbacks import Nav
from keyboards.main import home_btn, kb
from services import anime_service as svc
from utils.helpers import LINE, show

router = Router(name="favorites")


async def render_favorites(cb: CallbackQuery, s: AsyncSession, user: User, page: int = 0) -> None:
    items, total = await svc.favorites_page(s, user.id, page)
    if not items and page > 0:
        page = 0
        items, total = await svc.favorites_page(s, user.id, 0)
    if not items:
        await show(cb, f"❤️ <b>SEVIMLILAR</b>\n{LINE}\nHozircha sevimli animelaringiz yo'q.\n\n"
                       "💡 Anime sahifasida <b>❤️ SEVIMLILARGA QO'SHISH</b> tugmasini bosing.",
                   kb([B(text="📚 ANIME RO'YXATI", callback_data=Nav(to="list").pack())], [home_btn()]))
        return
    await show(cb, f"❤️ <b>SEVIMLILAR</b>\n{LINE}\nJami: <b>{total}</b> ta anime",
               anime_list_kb(items, "f", page, total))


@router.callback_query(Nav.filter(F.to == "favs"))
async def favorites(cb: CallbackQuery, session: AsyncSession, db_user: User):
    await render_favorites(cb, session, db_user)
    await cb.answer()
