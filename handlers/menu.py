"""Home navigation and graceful fallbacks (registered last)."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from keyboards.callbacks import Nav
from keyboards.main import main_menu
from utils.helpers import is_admin, show
from utils.texts import main_text

router = Router(name="menu")


@router.callback_query(Nav.filter(F.to == "home"))
async def home(cb: CallbackQuery, state: FSMContext, db_user: User):
    await state.set_state(None)
    await show(cb, main_text(db_user), main_menu(is_admin(db_user.id)))
    await cb.answer()


@router.message(F.text, ~F.text.startswith("/"))
async def free_text_search(message: Message, state: FSMContext, session: AsyncSession, db_user: User):
    """Any plain text outside a flow is treated as a search query."""
    query = message.text.strip()[:64]
    if not query:
        return
    from handlers.anime import render_results
    await state.update_data(last_query=query)
    await render_results(message, session, query, 0, db_user)


@router.message()
async def unknown_message(message: Message, db_user: User):
    await message.answer("🤔 Tushunmadim. Anime kodi yoki nomini yozing yoki menyudan foydalaning 👇",
                         reply_markup=main_menu(is_admin(db_user.id)))


@router.callback_query()
async def unknown_callback(cb: CallbackQuery):
    await cb.answer("⚠️ Bu tugma eskirgan yoki sizga ruxsat yo'q.", show_alert=True)
