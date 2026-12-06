"""Search, catalogue, anime card, episodes and video delivery."""
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.models import Anime, User
from keyboards.anime import anime_card_kb, anime_list_kb, episode_nav_kb, episodes_kb
from keyboards.callbacks import AnimeCB, EpCB, EpPage, Nav, Page
from keyboards.main import back_home, kb, home_btn
from services import anime_service as svc
from states.anime import Search
from utils.helpers import LINE, esc, is_admin, show
from utils.texts import anime_caption

router = Router(name="anime")
log = logging.getLogger(__name__)

PREMIUM_LOCK = ("🔒 <b>Bu anime faqat PREMIUM a'zolar uchun</b>\n\n"
                "💎 ANIMEDYA PREMIUM bilan barcha premium animelarni cheklovsiz tomosha qiling.")


def premium_lock_kb():
    return kb([B(text="💎 PREMIUM OLISH", callback_data=Nav(to="premium").pack())], [home_btn()])


async def render_anime(event: Message | CallbackQuery, s: AsyncSession, anime: Anime, user: User,
                       src: str = "h", page: int = 0) -> None:
    uploaded = await svc.episode_count(s, anime.id)
    fav = await svc.is_favorite(s, user.id, anime.id)
    await svc.add_view(s, anime.id)
    await show(event, anime_caption(anime, uploaded), anime_card_kb(anime, fav, src, page),
               photo=anime.poster_file_id or None)


async def render_results(event: Message | CallbackQuery, s: AsyncSession, query: str, page: int, user: User) -> None:
    items, total = await svc.search(s, query, page)
    if total == 1 and page == 0:
        return await render_anime(event, s, items[0], user, "h")
    if not items:
        text = (f"😔 <b>«{esc(query[:50])}»</b> bo'yicha hech narsa topilmadi.\n\n"
                "💡 Anime kodini yoki nomining bir qismini yozib ko'ring.")
        return await show(event, text, kb([B(text="🔍 QAYTA QIDIRISH", callback_data=Nav(to="search").pack())],
                                          [home_btn()]))
    await show(event, f"🔍 <b>Qidiruv natijalari</b> · «{esc(query[:50])}»\n{LINE}\nTopildi: <b>{total}</b> ta",
               anime_list_kb(items, "s", page, total))


@router.callback_query(Nav.filter(F.to == "search"))
async def ask_search(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Search.query)
    await show(cb, f"🔍 <b>ANIME QIDIRISH</b>\n{LINE}\nAnime <b>kodi</b> yoki <b>nomini</b> yuboring.\n\n"
                   "<i>Masalan: 125 yoki Naruto</i>", back_home())
    await cb.answer()


@router.message(Search.query, F.text)
async def do_search(message: Message, state: FSMContext, session: AsyncSession, db_user: User):
    query = message.text.strip()
    if len(query) < 1 or len(query) > 64:
        return await message.answer("⚠️ So'rov 1–64 belgi bo'lishi kerak.")
    await state.set_state(None)
    await state.update_data(last_query=query)
    await render_results(message, session, query, 0, db_user)


@router.callback_query(Nav.filter(F.to == "list"))
async def list_root(cb: CallbackQuery, session: AsyncSession):
    await _list(cb, session, 0)


async def _list(cb: CallbackQuery, s: AsyncSession, page: int):
    items, total = await svc.list_anime(s, page)
    if not items:
        await show(cb, "📚 <b>ANIME RO'YXATI</b>\n\nHozircha animelar qo'shilmagan. Tez orada! ✨", back_home())
    else:
        await show(cb, f"📚 <b>ANIME RO'YXATI</b>\n{LINE}\nJami: <b>{total}</b> ta anime\n"
                       "🎬 — oddiy · 💎 — premium", anime_list_kb(items, "l", page, total))
    await cb.answer()


@router.callback_query(Page.filter())
async def paginate(cb: CallbackQuery, callback_data: Page, session: AsyncSession, state: FSMContext, db_user: User):
    page = max(0, callback_data.page)
    if callback_data.kind == "l":
        return await _list(cb, session, page)
    if callback_data.kind == "f":
        from handlers.favorites import render_favorites
        await render_favorites(cb, session, db_user, page)
    elif callback_data.kind == "s":
        query = (await state.get_data()).get("last_query")
        if not query:
            await cb.answer("Qidiruv eskirgan, qaytadan qidiring.", show_alert=True)
            return
        await render_results(cb, session, query, page, db_user)
    await cb.answer()


@router.callback_query(AnimeCB.filter(F.action == "open"))
async def open_anime(cb: CallbackQuery, callback_data: AnimeCB, session: AsyncSession, db_user: User):
    anime = await svc.get(session, callback_data.id)
    if not anime or (not anime.is_published and not is_admin(cb.from_user.id)):
        return await cb.answer("❌ Anime topilmadi yoki o'chirilgan.", show_alert=True)
    await render_anime(cb, session, anime, db_user, callback_data.src, callback_data.page)
    await cb.answer()


@router.callback_query(AnimeCB.filter(F.action == "fav"))
async def fav_toggle(cb: CallbackQuery, callback_data: AnimeCB, session: AsyncSession, db_user: User):
    anime = await svc.get(session, callback_data.id)
    if not anime:
        return await cb.answer("❌ Anime topilmadi.", show_alert=True)
    added = await svc.toggle_favorite(session, db_user.id, anime.id)
    try:
        await cb.message.edit_reply_markup(reply_markup=anime_card_kb(anime, added, callback_data.src,
                                                                      callback_data.page))
    except TelegramBadRequest:
        pass
    await cb.answer("❤️ Sevimlilarga qo'shildi" if added else "💔 Sevimlilardan olib tashlandi")


def _can_watch(anime: Anime, user: User) -> bool:
    return not anime.is_premium or user.is_premium or is_admin(user.id)


@router.callback_query(EpPage.filter())
async def episodes(cb: CallbackQuery, callback_data: EpPage, session: AsyncSession, db_user: User):
    anime = await svc.get(session, callback_data.id)
    if not anime or (not anime.is_published and not is_admin(cb.from_user.id)):
        return await cb.answer("❌ Anime topilmadi.", show_alert=True)
    if not _can_watch(anime, db_user):
        await show(cb, PREMIUM_LOCK, premium_lock_kb())
        return await cb.answer()
    eps, total = await svc.episodes_page(session, anime.id, max(0, callback_data.page))
    if not total:
        return await cb.answer("⏳ Qismlar hali yuklanmagan. Tez orada!", show_alert=True)
    text = f"📺 <b>{esc(anime.title)}</b>\n{LINE}\nYuklangan qismlar: <b>{total}</b>\nQismni tanlang 👇"
    await show(cb, text, episodes_kb(anime, eps, callback_data.page, total, callback_data.src, callback_data.sp))
    await cb.answer()


@router.callback_query(EpCB.filter())
async def send_episode(cb: CallbackQuery, callback_data: EpCB, session: AsyncSession, db_user: User, bot: Bot):
    ep = await svc.get_episode(session, callback_data.id)
    anime = await svc.get(session, ep.anime_id) if ep else None
    if not ep or not anime or (not anime.is_published and not is_admin(cb.from_user.id)):
        return await cb.answer("❌ Qism topilmadi.", show_alert=True)
    # premium status is re-checked on every request (db_user is loaded fresh per update)
    if not _can_watch(anime, db_user):
        await cb.answer("🔒 Faqat PREMIUM uchun", show_alert=True)
        return await cb.message.answer(PREMIUM_LOCK, reply_markup=premium_lock_kb())
    caption = (f"🎬 <b>{esc(anime.title)}</b>\n📺 {ep.number}-qism"
               f"{(' · ' + esc(ep.title)) if ep.title else ''}\n\n🌌 @{settings.BOT_USERNAME}")
    markup = episode_nav_kb(ep, await svc.neighbor(session, ep, -1), await svc.neighbor(session, ep, 1))
    send = bot.send_document if ep.file_type == "document" else bot.send_video
    try:
        await send(cb.from_user.id, ep.file_id, caption=caption, reply_markup=markup,
                   protect_content=settings.PROTECT_CONTENT)
    except TelegramBadRequest as e:
        log.error("Episode %s send failed: %s", ep.id, e)
        return await cb.answer("⚠️ Video vaqtincha mavjud emas. Keyinroq urinib ko'ring.", show_alert=True)
    await svc.record_watch(session, db_user.id, ep)
    await cb.answer()
