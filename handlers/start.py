"""/start — welcome, subscription gate, deep links (t.me/bot?start=CODE)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from keyboards.main import main_menu
from middlewares.subscription import send_subscription_screen
from services import anime_service
from services.subscription_service import missing_channels
from utils.helpers import is_admin
from utils.texts import WELCOME, main_text

router = Router(name="start")


async def send_main(message: Message, user: User) -> None:
    await message.answer(main_text(user), reply_markup=main_menu(is_admin(user.id)))


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, session: AsyncSession, db_user: User,
                    bot: Bot, state: FSMContext):
    await state.clear()
    await message.answer(WELCOME)
    if command.args:
        await state.update_data(deep_code=command.args[:32])
    if not is_admin(db_user.id):
        missing = await missing_channels(bot, session, db_user.id, use_cache=False)
        if missing:
            return await send_subscription_screen(message, session, missing)
    await open_deep_link_or_menu(message, session, db_user, state)


async def open_deep_link_or_menu(message: Message, session: AsyncSession, user: User, state: FSMContext):
    code = (await state.get_data()).get("deep_code")
    if code:
        await state.update_data(deep_code=None)
        anime = await anime_service.by_code(session, code)
        if anime and anime.is_published:
            from handlers.anime import render_anime
            return await render_anime(message, session, anime, user)
    await send_main(message, user)


@router.message(Command("menu"))
@router.message(Command("cancel"))
async def cmd_menu(message: Message, state: FSMContext, session: AsyncSession, db_user: User, bot: Bot):
    await state.set_state(None)
    if not is_admin(db_user.id):
        missing = await missing_channels(bot, session, db_user.id)
        if missing:
            return await send_subscription_screen(message, session, missing)
    await send_main(message, db_user)


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()
