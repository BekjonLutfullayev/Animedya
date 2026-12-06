"""👑 ANIMEDYA admin panel (only ADMIN_IDS)."""
import asyncio
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, Filter, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.database import Session, get_setting, set_setting
from database.models import Anime, AnimeType, Channel, PaymentStatus, User
from keyboards import admin as akb
from keyboards.callbacks import Adm, AdmAnime, AdmChan, AdmEp, AdmPage, AdmPay, AdmSet, AdmUser
from services import anime_service as svc
from services import payment_service as pay
from services import premium_service, subscription_service, user_service
from states.anime import AddAnime, AdminInput, EditAnime, Episodes
from utils.helpers import CODE_RE, LINE, esc, fmt_dt, is_admin, money, show
from utils.texts import anime_caption

log = logging.getLogger(__name__)


class IsAdmin(Filter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and is_admin(user.id))


router = Router(name="admin")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

ADMIN_TEXT = f"👑 <b>ANIMEDYA · ADMIN PANEL</b>\n{LINE}\nBo'limni tanlang 👇"
FIELD_NAMES = {"title": "nomi", "code": "kodi", "description": "tavsifi", "genre": "janri", "year": "yili",
               "total_episodes": "umumiy qismlar soni"}


# ======================= helpers =======================
def parse_year(text: str) -> int | None:
    return int(text) if text.isdigit() and 1900 <= int(text) <= 2100 else None


def parse_int(text: str, hi: int = 10000) -> int | None:
    return int(text) if text.isdigit() and 0 <= int(text) <= hi else None


async def admin_card(event, s: AsyncSession, anime: Anime) -> None:
    uploaded = await svc.episode_count(s, anime.id)
    extra = (f"\n{LINE}\n🆔 ID: {anime.id} · 👁 {anime.views} ko'rish\n"
             f"📢 Holat: {'✅ Nashr qilingan' if anime.is_published else '🚫 Yashirin'}")
    text = anime_caption(anime, uploaded, limit=1000 - len(extra))
    await show(event, text + extra, akb.anime_admin_kb(anime), photo=anime.poster_file_id)


# ======================= menu =======================
@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(ADMIN_TEXT, reply_markup=akb.admin_menu())


@router.callback_query(Adm.filter(F.action.in_({"menu", "cancel"})))
async def adm_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, ADMIN_TEXT, akb.admin_menu())
    await cb.answer()


@router.callback_query(Adm.filter(F.action == "stats"))
async def adm_stats(cb: CallbackQuery, session: AsyncSession):
    st = await user_service.stats(session)
    text = (f"📊 <b>STATISTIKA</b>\n{LINE}\n"
            f"👥 Jami foydalanuvchilar: <b>{st['users']}</b>\n"
            f"🟢 Faol (7 kun): <b>{st['active']}</b>\n"
            f"💎 Faol premium: <b>{st['premium_users']}</b>\n{LINE}\n"
            f"🎬 Oddiy anime: <b>{st['normal']}</b>\n"
            f"💎 Premium anime: <b>{st['premium_anime']}</b>\n"
            f"📺 Jami qismlar: <b>{st['episodes']}</b>\n{LINE}\n"
            f"⏳ Kutilayotgan to'lovlar: <b>{st['pending']}</b>\n"
            f"✅ Tasdiqlangan to'lovlar: <b>{st['approved']}</b>\n"
            f"💰 Jami tushum: <b>{money(st['revenue'])}</b>")
    await show(cb, text, akb.back_admin())
    await cb.answer()


# ======================= add anime (FSM) =======================
@router.callback_query(Adm.filter(F.action.in_({"add_normal", "add_premium"})))
async def add_start(cb: CallbackQuery, callback_data: Adm, state: FSMContext):
    kind = AnimeType.PREMIUM if callback_data.action == "add_premium" else AnimeType.NORMAL
    await state.clear()
    await state.set_state(AddAnime.title)
    await state.update_data(type=kind.value)
    label = "💎 PREMIUM" if kind == AnimeType.PREMIUM else "➕ ODDIY"
    await show(cb, f"{label} <b>ANIME QO'SHISH</b>\n{LINE}\n1/7 · Anime <b>nomini</b> yuboring:", akb.cancel())
    await cb.answer()


@router.message(AddAnime.title, F.text)
async def add_title(message: Message, state: FSMContext):
    title = message.text.strip()
    if not 1 <= len(title) <= 255:
        return await message.answer("⚠️ Nom 1–255 belgi bo'lishi kerak.")
    await state.update_data(title=title)
    await state.set_state(AddAnime.code)
    await message.answer("2/7 · Anime <b>kodini</b> yuboring (lotin harf/raqam, masalan: <code>125</code>):",
                         reply_markup=akb.cancel())


@router.message(AddAnime.code, F.text)
async def add_code(message: Message, state: FSMContext, session: AsyncSession):
    code = message.text.strip()
    if not CODE_RE.match(code):
        return await message.answer("⚠️ Kod faqat lotin harf, raqam, - va _ dan iborat bo'lsin (max 32).")
    if await svc.by_code(session, code):
        return await message.answer("⚠️ Bu kod band. Boshqa kod kiriting.")
    await state.update_data(code=code)
    await state.set_state(AddAnime.poster)
    await message.answer("3/7 · Anime <b>posterini</b> rasm sifatida yuboring:", reply_markup=akb.skip_cancel())


@router.message(AddAnime.poster, F.photo)
async def add_poster(message: Message, state: FSMContext):
    await state.update_data(poster=message.photo[-1].file_id)
    await _ask_description(message, state)


async def _ask_description(message: Message, state: FSMContext):
    await state.set_state(AddAnime.description)
    await message.answer("4/7 · Anime <b>tavsifini</b> yuboring:", reply_markup=akb.skip_cancel())


@router.message(AddAnime.description, F.text)
async def add_desc(message: Message, state: FSMContext):
    await state.update_data(description=message.text.strip()[:3000])
    await _ask_genre(message, state)


async def _ask_genre(message: Message, state: FSMContext):
    await state.set_state(AddAnime.genre)
    await message.answer("5/7 · <b>Janr</b>ni yuboring (masalan: Jangari, Sarguzasht):", reply_markup=akb.skip_cancel())


@router.message(AddAnime.genre, F.text)
async def add_genre(message: Message, state: FSMContext):
    await state.update_data(genre=message.text.strip()[:255])
    await _ask_year(message, state)


async def _ask_year(message: Message, state: FSMContext):
    await state.set_state(AddAnime.year)
    await message.answer("6/7 · <b>Chiqarilgan yil</b>ni yuboring (masalan: 2023):", reply_markup=akb.skip_cancel())


@router.message(AddAnime.year, F.text)
async def add_year(message: Message, state: FSMContext):
    year = parse_year(message.text.strip())
    if year is None:
        return await message.answer("⚠️ Yil 1900–2100 oralig'ida bo'lishi kerak.")
    await state.update_data(year=year)
    await _ask_episodes(message, state)


async def _ask_episodes(message: Message, state: FSMContext):
    await state.set_state(AddAnime.episodes)
    await message.answer("7/7 · <b>Umumiy qismlar soni</b>ni yuboring (noma'lum bo'lsa 0):", reply_markup=akb.cancel())


@router.message(AddAnime.episodes, F.text)
async def add_episodes_count(message: Message, state: FSMContext):
    n = parse_int(message.text.strip())
    if n is None:
        return await message.answer("⚠️ 0–10000 oralig'idagi son kiriting.")
    await state.update_data(total_episodes=n)
    await state.set_state(AddAnime.confirm)
    d = await state.get_data()
    preview = (f"🧾 <b>Tekshiring:</b>\n{LINE}\n🎬 {esc(d['title'])}\n🔢 Kod: <code>{esc(d['code'])}</code>\n"
               f"🎭 {esc(d.get('genre', '—'))} · 📅 {d.get('year', '—')} · 🎞 {n} qism\n"
               f"🔐 {'💎 PREMIUM' if d['type'] == 'PREMIUM' else '🆓 ODDIY'}\n"
               f"🖼 Poster: {'✅' if d.get('poster') else '—'}\n📝 {esc((d.get('description') or '—')[:300])}")
    await message.answer(preview, reply_markup=akb.confirm_save())


@router.callback_query(Adm.filter(F.action == "skip"))
async def add_skip(cb: CallbackQuery, state: FSMContext):
    st = await state.get_state()
    steps = {AddAnime.poster.state: _ask_description, AddAnime.description.state: _ask_genre,
             AddAnime.genre.state: _ask_year, AddAnime.year.state: _ask_episodes}
    if st not in steps:
        return await cb.answer("Bu bosqichni o'tkazib bo'lmaydi.", show_alert=True)
    await cb.answer("⏭ O'tkazildi")
    await steps[st](cb.message, state)


@router.callback_query(Adm.filter(F.action == "save"), AddAnime.confirm)
async def add_save(cb: CallbackQuery, state: FSMContext, session: AsyncSession):
    d = await state.get_data()
    anime = await svc.create(session, title=d["title"], code=d["code"], poster_file_id=d.get("poster"),
                             description=d.get("description", ""), genre=d.get("genre", ""), year=d.get("year"),
                             total_episodes=d.get("total_episodes", 0), type=AnimeType(d["type"]))
    await state.clear()
    if not anime:
        return await cb.answer("❌ Saqlab bo'lmadi: kod band bo'lishi mumkin.", show_alert=True)
    await user_service.log_admin(session, cb.from_user.id, "anime_add", f"{anime.id}:{anime.code}")
    await cb.answer("✅ Anime saqlandi!")
    await cb.message.answer("✅ Anime qo'shildi. Endi <b>➕ Qism qo'shish</b> orqali videolarni yuklang.")
    await admin_card(cb.message, session, anime)


# ======================= pick anime by code =======================
PICK_PURPOSE = {"edit": "✏️ tahrirlash", "delete": "🗑 o'chirish", "add_ep": "📺 qism qo'shish"}


@router.callback_query(Adm.filter(F.action.in_(set(PICK_PURPOSE))))
async def pick_start(cb: CallbackQuery, callback_data: Adm, state: FSMContext):
    await state.clear()
    await state.set_state(EditAnime.pick)
    await state.update_data(purpose=callback_data.action)
    await show(cb, f"🔎 {PICK_PURPOSE[callback_data.action].capitalize()} uchun anime <b>kodini</b> yuboring.\n"
                   "<i>Yoki 📋 BARCHA ANIMELAR bo'limidan tanlang.</i>", akb.cancel())
    await cb.answer()


@router.message(EditAnime.pick, F.text)
async def pick_code(message: Message, state: FSMContext, session: AsyncSession):
    anime = await svc.by_code(session, message.text.strip())
    if not anime:
        return await message.answer("❌ Bunday kodli anime topilmadi. Qayta yuboring:", reply_markup=akb.cancel())
    purpose = (await state.get_data()).get("purpose")
    await state.clear()
    if purpose == "delete":
        await message.answer(f"🗑 <b>{esc(anime.title)}</b> (#{esc(anime.code)}) va uning barcha qismlari "
                             "o'chirilsinmi?", reply_markup=akb.confirm_delete_anime(anime.id))
    elif purpose == "add_ep":
        await _start_upload(message, state, session, anime)
    else:
        await admin_card(message, session, anime)


@router.callback_query(Adm.filter(F.action == "all"))
async def all_anime(cb: CallbackQuery, session: AsyncSession):
    await _anime_page(cb, session, 0)


@router.callback_query(AdmPage.filter(F.kind == "anime"))
async def all_anime_page(cb: CallbackQuery, callback_data: AdmPage, session: AsyncSession):
    await _anime_page(cb, session, max(0, callback_data.page))


async def _anime_page(cb: CallbackQuery, s: AsyncSession, page: int):
    items, total = await svc.list_anime(s, page, published_only=False)
    await show(cb, f"📋 <b>BARCHA ANIMELAR</b> · {total} ta\n🚫 — yashirin", akb.admin_anime_list(items, page, total))
    await cb.answer()


# ======================= anime card actions =======================
async def _load(cb: CallbackQuery, s: AsyncSession, anime_id: int) -> Anime | None:
    anime = await svc.get(s, anime_id)
    if not anime:
        await cb.answer("❌ Anime topilmadi (o'chirilgan bo'lishi mumkin).", show_alert=True)
    return anime


@router.callback_query(AdmAnime.filter(F.action == "view"))
async def a_view(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession, state: FSMContext):
    await state.clear()
    if anime := await _load(cb, session, callback_data.id):
        await admin_card(cb, session, anime)
        await cb.answer()


@router.callback_query(AdmAnime.filter(F.action == "f"))
async def a_field(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession, state: FSMContext):
    if callback_data.field not in FIELD_NAMES or not await _load(cb, session, callback_data.id):
        return await cb.answer("❌ Noto'g'ri amal.", show_alert=True)
    await state.set_state(EditAnime.field)
    await state.update_data(anime_id=callback_data.id, field=callback_data.field)
    await cb.message.answer(f"✏️ Yangi <b>{FIELD_NAMES[callback_data.field]}</b>ni yuboring:", reply_markup=akb.cancel())
    await cb.answer()


@router.message(EditAnime.field, F.text)
async def a_field_save(message: Message, state: FSMContext, session: AsyncSession):
    d = await state.get_data()
    anime = await svc.get(session, d.get("anime_id", 0))
    field, raw = d.get("field"), message.text.strip()
    if not anime or field not in FIELD_NAMES:
        await state.clear()
        return await message.answer("❌ Anime topilmadi.", reply_markup=akb.back_admin())
    if field == "code":
        if not CODE_RE.match(raw):
            return await message.answer("⚠️ Noto'g'ri kod formati.")
        value = raw
    elif field == "year":
        value = parse_year(raw)
        if value is None:
            return await message.answer("⚠️ Yil 1900–2100 oralig'ida bo'lsin.")
    elif field == "total_episodes":
        value = parse_int(raw)
        if value is None:
            return await message.answer("⚠️ 0–10000 oralig'idagi son kiriting.")
    else:
        limit = {"title": 255, "genre": 255, "description": 3000}[field]
        if not raw:
            return await message.answer("⚠️ Bo'sh qiymat qabul qilinmaydi.")
        value = raw[:limit]
    if not await svc.update_field(session, anime, field, value):
        return await message.answer("⚠️ Saqlab bo'lmadi (kod band bo'lishi mumkin). Boshqa qiymat yuboring.")
    await state.clear()
    await user_service.log_admin(session, message.from_user.id, "anime_edit", f"{anime.id}:{field}")
    await message.answer("✅ Saqlandi.")
    await admin_card(message, session, anime)


@router.callback_query(AdmAnime.filter(F.action == "poster"))
async def a_poster(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession, state: FSMContext):
    if not await _load(cb, session, callback_data.id):
        return
    await state.set_state(EditAnime.poster)
    await state.update_data(anime_id=callback_data.id)
    await cb.message.answer("🖼 Yangi posterni rasm sifatida yuboring:", reply_markup=akb.cancel())
    await cb.answer()


@router.message(EditAnime.poster, F.photo)
async def a_poster_save(message: Message, state: FSMContext, session: AsyncSession):
    anime = await svc.get(session, (await state.get_data()).get("anime_id", 0))
    await state.clear()
    if not anime:
        return await message.answer("❌ Anime topilmadi.", reply_markup=akb.back_admin())
    await svc.update_field(session, anime, "poster_file_id", message.photo[-1].file_id)
    await user_service.log_admin(session, message.from_user.id, "anime_poster", str(anime.id))
    await admin_card(message, session, anime)


@router.callback_query(AdmAnime.filter(F.action.in_({"type", "pub"})))
async def a_toggle(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession):
    anime = await _load(cb, session, callback_data.id)
    if not anime:
        return
    if callback_data.action == "type":
        new = AnimeType.NORMAL if anime.is_premium else AnimeType.PREMIUM
        await svc.update_field(session, anime, "type", new)
        msg = f"Turi: {'💎 PREMIUM' if new == AnimeType.PREMIUM else '🆓 ODDIY'}"
    else:
        await svc.update_field(session, anime, "is_published", not anime.is_published)
        msg = "✅ Nashr qilindi" if anime.is_published else "🚫 Yashirildi"
    await user_service.log_admin(session, cb.from_user.id, f"anime_{callback_data.action}", str(anime.id))
    await admin_card(cb, session, anime)
    await cb.answer(msg)


@router.callback_query(AdmAnime.filter(F.action == "del"))
async def a_del(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession):
    if anime := await _load(cb, session, callback_data.id):
        await show(cb, f"🗑 <b>{esc(anime.title)}</b> (#{esc(anime.code)}) va uning barcha qismlari o'chirilsinmi?\n"
                       "<i>Bu amalni qaytarib bo'lmaydi.</i>", akb.confirm_delete_anime(anime.id))
        await cb.answer()


@router.callback_query(AdmAnime.filter(F.action == "delok"))
async def a_del_ok(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession):
    anime = await svc.get(session, callback_data.id)
    title = anime.title if anime else ""
    if not anime or not await svc.delete_anime(session, callback_data.id):
        return await cb.answer("❌ Allaqachon o'chirilgan.", show_alert=True)
    await user_service.log_admin(session, cb.from_user.id, "anime_delete", f"{callback_data.id}:{title}")
    await show(cb, f"✅ <b>{esc(title)}</b> o'chirildi.", akb.back_admin())
    await cb.answer("O'chirildi")


# ======================= episodes =======================
@router.callback_query(AdmAnime.filter(F.action == "eps"))
async def a_eps(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession):
    anime = await _load(cb, session, callback_data.id)
    if not anime:
        return
    page = max(0, callback_data.page)
    eps, total = await svc.episodes_page(session, anime.id, page)
    await show(cb, f"📺 <b>{esc(anime.title)}</b> · qismlar: {total}\nO'chirish uchun qismni bosing.",
               akb.episodes_admin(anime.id, eps, page, total))
    await cb.answer()


@router.callback_query(AdmEp.filter(F.action == "ask"))
async def ep_ask(cb: CallbackQuery, callback_data: AdmEp, session: AsyncSession):
    ep = await svc.get_episode(session, callback_data.id)
    if not ep:
        return await cb.answer("❌ Qism topilmadi.", show_alert=True)
    await show(cb, f"🗑 <b>{ep.number}-qism</b> o'chirilsinmi?", akb.confirm_delete_ep(ep, callback_data.page))
    await cb.answer()


@router.callback_query(AdmEp.filter(F.action == "ok"))
async def ep_delete(cb: CallbackQuery, callback_data: AdmEp, session: AsyncSession):
    ok = await svc.delete_episode(session, callback_data.id)
    if ok:
        await user_service.log_admin(session, cb.from_user.id, "episode_delete", str(callback_data.id))
    anime = await svc.get(session, callback_data.anime)
    if anime:
        eps, total = await svc.episodes_page(session, anime.id, 0)
        await show(cb, f"📺 <b>{esc(anime.title)}</b> · qismlar: {total}", akb.episodes_admin(anime.id, eps, 0, total))
    await cb.answer("✅ O'chirildi" if ok else "Allaqachon o'chirilgan")


async def _start_upload(message: Message, state: FSMContext, s: AsyncSession, anime: Anime):
    await state.set_state(Episodes.upload)
    await state.update_data(anime_id=anime.id)
    nxt = await svc.next_number(s, anime.id)
    await message.answer(
        f"📺 <b>{esc(anime.title)}</b> uchun videolarni yuboring.\n{LINE}\n"
        f"• Keyingi qism raqami: <b>{nxt}</b> (avtomatik)\n"
        "• Raqamni o'zingiz belgilash: izohga <code>12</code> yoki <code>12 | Sarlavha</code> yozing\n"
        "• Bir nechta videoni ketma-ket yuborish mumkin\n\nTugatgach <b>✅ TUGATISH</b> ni bosing.",
        reply_markup=akb.finish_upload())


@router.callback_query(AdmAnime.filter(F.action == "addep"))
async def a_addep(cb: CallbackQuery, callback_data: AdmAnime, session: AsyncSession, state: FSMContext):
    if anime := await _load(cb, session, callback_data.id):
        await _start_upload(cb.message, state, session, anime)
        await cb.answer()


CAPTION_RE = re.compile(r"^\s*(\d{1,5})\s*(?:[|:.\-–]\s*(.*))?$", re.S)
_upload_locks: dict[int, asyncio.Lock] = {}


@router.message(Episodes.upload, F.video | F.document)
async def upload_episode(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    if message.document and not (message.document.mime_type or "").startswith("video/"):
        return await message.answer("⚠️ Faqat video fayl qabul qilinadi.")
    anime_id = (await state.get_data()).get("anime_id", 0)
    lock = _upload_locks.setdefault(anime_id, asyncio.Lock())
    async with lock:  # serialize auto-numbering for albums sent at once
        anime = await svc.get(session, anime_id)
        if not anime:
            await state.clear()
            return await message.answer("❌ Anime topilmadi.", reply_markup=akb.back_admin())
        file = message.video or message.document
        ftype = "video" if message.video else "document"
        caption = (message.caption or "").strip()
        m = CAPTION_RE.match(caption) if caption else None
        number = int(m.group(1)) if m else await svc.next_number(session, anime.id)
        title = ((m.group(2) or "").strip() if m else caption)[:255] or None
        storage_id = None
        if settings.STORAGE_CHANNEL_ID:
            try:
                copied = await bot.copy_message(settings.STORAGE_CHANNEL_ID, message.chat.id, message.message_id,
                                                caption=f"#{anime.code} · {number}-qism")
                storage_id = copied.message_id
            except TelegramAPIError as e:
                log.warning("Storage channel copy failed: %s", e)
        ep = await svc.add_episode(session, anime.id, number, file.file_id, ftype, title, storage_id)
    if not ep:
        return await message.answer(f"⚠️ {number}-qism allaqachon mavjud. Boshqa raqam yozing yoki avval "
                                    "eski qismni o'chiring.", reply_markup=akb.finish_upload())
    await user_service.log_admin(session, message.from_user.id, "episode_add", f"{anime.id}:{number}")
    await message.answer(f"✅ <b>{number}-qism</b> saqlandi.", reply_markup=akb.finish_upload())


@router.message(Episodes.upload)
async def upload_wrong(message: Message):
    await message.answer("📹 Video yuboring yoki ✅ TUGATISH ni bosing.", reply_markup=akb.finish_upload())


# ======================= payments =======================
@router.callback_query(Adm.filter(F.action == "payments"))
async def payments_menu(cb: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    st = await user_service.stats(session)
    await show(cb, f"💳 <b>PREMIUM TO'LOVLAR</b>\n{LINE}\n⏳ Kutilmoqda: <b>{st['pending']}</b>\n"
                   f"✅ Tasdiqlangan: <b>{st['approved']}</b>\n💰 Tushum: <b>{money(st['revenue'])}</b>",
               akb.payments_menu(st["pending"]))
    await cb.answer()


@router.callback_query(AdmPage.filter(F.kind.in_({"pend", "hist"})))
async def payments_list(cb: CallbackQuery, callback_data: AdmPage, session: AsyncSession):
    status = PaymentStatus.PENDING if callback_data.kind == "pend" else None
    page = max(0, callback_data.page)
    items, total = await pay.page(session, status, page)
    title = "⏳ KUTILAYOTGAN TO'LOVLAR" if status else "📜 TO'LOVLAR TARIXI"
    empty = "\n\n<i>Hozircha bo'sh.</i>" if not items else ""
    await show(cb, f"<b>{title}</b> · {total} ta{empty}", akb.payments_list(items, callback_data.kind, page, total))
    await cb.answer()


def payment_text(p) -> str:
    u = p.user
    return (f"💳 <b>To'lov #{p.id}</b>\n{LINE}\n"
            f"👤 {esc(u.first_name)} {('@' + esc(u.username)) if u.username else ''}\n🆔 <code>{u.id}</code>\n"
            f"💎 {p.plan.name} · {money(p.amount)} · {p.days} kun\n"
            f"📅 Yuborilgan: {fmt_dt(p.created_at)}\n"
            f"📌 Holat: <b>{pay.STATUS_LABEL[p.status]}</b>"
            + (f"\n🕓 Ko'rib chiqilgan: {fmt_dt(p.processed_at)} · admin <code>{p.admin_id}</code>"
               if p.processed_at else ""))


@router.callback_query(AdmPay.filter(F.action == "view"))
async def payment_view(cb: CallbackQuery, callback_data: AdmPay, session: AsyncSession):
    p = await pay.get(session, callback_data.id)
    if not p:
        return await cb.answer("❌ To'lov topilmadi.", show_alert=True)
    await cb.message.answer_photo(p.receipt_file_id, caption=payment_text(p),
                                  reply_markup=akb.payment_actions(p.id, p.status == PaymentStatus.PENDING))
    await cb.answer()


@router.callback_query(AdmPay.filter(F.action.in_({"ok", "no"})))
async def payment_decide(cb: CallbackQuery, callback_data: AdmPay, session: AsyncSession, bot: Bot):
    approve = callback_data.action == "ok"
    p = await (pay.approve if approve else pay.reject)(session, callback_data.id, cb.from_user.id)
    if not p:
        cur = await pay.get(session, callback_data.id)
        state_txt = pay.STATUS_LABEL[cur.status] if cur else "topilmadi"
        return await cb.answer(f"⚠️ Bu to'lov allaqachon ko'rib chiqilgan: {state_txt}", show_alert=True)
    await user_service.log_admin(session, cb.from_user.id, "payment_" + ("approve" if approve else "reject"), str(p.id))
    try:
        await cb.message.edit_caption(caption=payment_text(p), reply_markup=akb.payment_actions(p.id, False))
    except TelegramBadRequest:
        pass
    user_msg = (f"🎉 <b>To'lovingiz tasdiqlandi!</b>\n\n💎 {p.plan.name} faollashtirildi.\n"
                f"⏳ Amal qilish muddati: <b>{fmt_dt(p.user.premium_until)}</b> gacha\n\nYoqimli tomosha! 🍿"
                if approve else
                f"❌ <b>To'lov #{p.id} rad etildi.</b>\n\nChek noto'g'ri yoki to'lov topilmadi. "
                "Savollar bo'lsa, administratorga murojaat qiling.")
    try:
        await bot.send_message(p.user_id, user_msg)
    except TelegramAPIError as e:
        log.info("Cannot notify user %s: %s", p.user_id, e)
    await cb.answer("✅ Tasdiqlandi" if approve else "❌ Rad etildi")


# ======================= users =======================
@router.callback_query(Adm.filter(F.action == "users"))
async def users_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(AdminInput.user_id)
    await show(cb, f"👥 <b>FOYDALANUVCHILAR</b>\n{LINE}\nFoydalanuvchining <b>Telegram ID</b> raqamini "
                   "yoki @username ni yuboring:", akb.cancel())
    await cb.answer()


async def user_card(event, s: AsyncSession, u: User):
    watched, favs = await user_service.profile_counts(s, u.id)
    blocked = "ha" if u.is_blocked else "yo'q"
    text = (f"👤 <b>FOYDALANUVCHI</b>\n{LINE}\n🆔 <code>{u.id}</code>\n"
            f"📛 {('@' + esc(u.username)) if u.username else '—'} · {esc(u.first_name)}\n"
            f"📅 Ro'yxatdan o'tgan: {fmt_dt(u.created_at)}\n🕓 Oxirgi faollik: {fmt_dt(u.last_active_at)}\n"
            f"📺 Ko'rilgan: {watched} · ❤️ Sevimli: {favs}\n"
            f"🚫 Botni bloklagan: {blocked}\n{LINE}\n"
            f"🔐 Status: {'💎 PREMIUM' if u.is_premium else '🆓 ODDIY'}\n"
            f"⏳ Premium tugashi: {fmt_dt(u.premium_until) if u.is_premium else '—'}")
    await show(event, text, akb.user_actions(u.id, u.is_premium))


@router.message(AdminInput.user_id, F.text)
async def users_find(message: Message, state: FSMContext, session: AsyncSession):
    q = message.text.strip()
    if q.lstrip("-").isdigit():
        u = await user_service.get_user(session, int(q))
    else:
        u = await session.scalar(select(User).where(User.username.ilike(q.lstrip("@"))))
    if not u:
        return await message.answer("❌ Foydalanuvchi topilmadi (u botga /start bosgan bo'lishi kerak).",
                                    reply_markup=akb.cancel())
    await state.clear()
    await user_card(message, session, u)


@router.callback_query(AdmUser.filter(F.action == "view"))
async def user_view(cb: CallbackQuery, callback_data: AdmUser, session: AsyncSession):
    u = await user_service.get_user(session, callback_data.id)
    if not u:
        return await cb.answer("❌ Topilmadi", show_alert=True)
    await user_card(cb, session, u)
    await cb.answer()


async def _notify_grant(bot: Bot, u: User, days: int):
    try:
        await bot.send_message(u.id, f"🎁 Sizga <b>{days} kunlik 💎 PREMIUM</b> berildi!\n"
                                     f"⏳ Amal qiladi: <b>{fmt_dt(u.premium_until)}</b> gacha")
    except TelegramAPIError:
        pass


@router.callback_query(AdmUser.filter(F.action == "grant"))
async def user_grant(cb: CallbackQuery, callback_data: AdmUser, session: AsyncSession, bot: Bot):
    if callback_data.days not in (7, 30, 90):
        return await cb.answer("❌ Noto'g'ri muddat", show_alert=True)
    u = await premium_service.grant(session, callback_data.id, callback_data.days)
    if not u:
        return await cb.answer("❌ Topilmadi", show_alert=True)
    await user_service.log_admin(session, cb.from_user.id, "premium_grant", f"{u.id}:{callback_data.days}")
    await _notify_grant(bot, u, callback_data.days)
    await user_card(cb, session, u)
    await cb.answer(f"✅ +{callback_data.days} kun")


@router.callback_query(AdmUser.filter(F.action == "custom"))
async def user_custom(cb: CallbackQuery, callback_data: AdmUser, state: FSMContext):
    await state.set_state(AdminInput.custom_days)
    await state.update_data(target=callback_data.id)
    await cb.message.answer("✍️ Necha kun premium berilsin? (1–3650)", reply_markup=akb.cancel())
    await cb.answer()


@router.message(AdminInput.custom_days, F.text)
async def user_custom_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    days = parse_int(message.text.strip(), 3650)
    if not days:
        return await message.answer("⚠️ 1–3650 oralig'ida son kiriting.")
    u = await premium_service.grant(session, (await state.get_data()).get("target", 0), days)
    await state.clear()
    if not u:
        return await message.answer("❌ Topilmadi", reply_markup=akb.back_admin())
    await user_service.log_admin(session, message.from_user.id, "premium_grant", f"{u.id}:{days}")
    await _notify_grant(bot, u, days)
    await user_card(message, session, u)


@router.callback_query(AdmUser.filter(F.action == "revoke"))
async def user_revoke_ask(cb: CallbackQuery, callback_data: AdmUser):
    await show(cb, f"🚫 <code>{callback_data.id}</code> foydalanuvchidan premium olinsinmi?",
               akb.confirm_revoke(callback_data.id))
    await cb.answer()


@router.callback_query(AdmUser.filter(F.action == "revok"))
async def user_revoke(cb: CallbackQuery, callback_data: AdmUser, session: AsyncSession, bot: Bot):
    u = await premium_service.revoke(session, callback_data.id)
    if not u:
        return await cb.answer("❌ Topilmadi", show_alert=True)
    await user_service.log_admin(session, cb.from_user.id, "premium_revoke", str(u.id))
    try:
        await bot.send_message(u.id, "ℹ️ Sizning 💎 PREMIUM obunangiz administrator tomonidan bekor qilindi.")
    except TelegramAPIError:
        pass
    await user_card(cb, session, u)
    await cb.answer("Premium olindi")


# ======================= channels =======================
async def _channels(event, s: AsyncSession):
    chans = list(await s.scalars(select(Channel).order_by(Channel.id)))
    insta = await get_setting(s, "instagram_url", "—")
    text = (f"📢 <b>OBUNA KANALLARI</b>\n{LINE}\n🟢 faol · ⚪️ o'chirilgan (bosib almashtiring)\n"
            f"📸 Instagram: {esc(insta)}\n\n<i>Bot har bir kanalda ADMIN bo'lishi shart.</i>")
    await show(event, text, akb.channels_kb(chans))


@router.callback_query(Adm.filter(F.action == "channels"))
async def channels(cb: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    await _channels(cb, session)
    await cb.answer()


@router.callback_query(AdmChan.filter(F.action == "toggle"))
async def channel_toggle(cb: CallbackQuery, callback_data: AdmChan, session: AsyncSession):
    ch = await session.get(Channel, callback_data.id)
    if not ch:
        return await cb.answer("❌ Topilmadi", show_alert=True)
    ch.is_active = not ch.is_active
    await session.commit()
    subscription_service.reset_cache()
    await _channels(cb, session)
    await cb.answer("🟢 Yoqildi" if ch.is_active else "⚪️ O'chirildi")


@router.callback_query(AdmChan.filter(F.action == "del"))
async def channel_del_ask(cb: CallbackQuery, callback_data: AdmChan, session: AsyncSession):
    ch = await session.get(Channel, callback_data.id)
    if not ch:
        return await cb.answer("❌ Topilmadi", show_alert=True)
    await show(cb, f"🗑 <b>{esc(ch.title or ch.chat_id)}</b> majburiy obunadan o'chirilsinmi?",
               akb.confirm_delete_channel(ch.id))
    await cb.answer()


@router.callback_query(AdmChan.filter(F.action == "delok"))
async def channel_del(cb: CallbackQuery, callback_data: AdmChan, session: AsyncSession):
    ch = await session.get(Channel, callback_data.id)
    if ch:
        await session.delete(ch)
        await session.commit()
        subscription_service.reset_cache()
        await user_service.log_admin(session, cb.from_user.id, "channel_delete", ch.chat_id)
    await _channels(cb, session)
    await cb.answer("O'chirildi")


@router.callback_query(Adm.filter(F.action == "chan_add"))
async def channel_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AdminInput.channel)
    await cb.message.answer(
        "➕ Kanalni yuboring:\n• <code>@kanal_username</code>\n"
        "• yoki <code>-1001234567890 https://t.me/+taklif_havola</code> (yopiq kanal uchun)\n\n"
        "❗ Avval botni kanalga <b>admin</b> qilib qo'shing.", reply_markup=akb.cancel())
    await cb.answer()


@router.message(AdminInput.channel, F.text)
async def channel_add_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot):
    parts = message.text.split()
    chat_id = parts[0].strip()
    url = parts[1].strip() if len(parts) > 1 else ""
    if not (re.fullmatch(r"@[A-Za-z0-9_]{4,32}", chat_id) or re.fullmatch(r"-100\d{5,15}", chat_id)):
        return await message.answer("⚠️ Format noto'g'ri. @username yoki -100... ID yuboring.")
    if url and not url.startswith("https://t.me/"):
        return await message.answer("⚠️ Havola https://t.me/ bilan boshlanishi kerak.")
    if not url and chat_id.startswith("@"):
        url = f"https://t.me/{chat_id[1:]}"
    if not url:
        return await message.answer("⚠️ Yopiq kanal uchun taklif havolasini ham yuboring.")
    ok, title = await subscription_service.bot_can_check(bot, chat_id)
    if not ok:
        return await message.answer(f"❌ Bot bu kanalda admin emas yoki kanal topilmadi.\n<i>{esc(title)}</i>")
    if await session.scalar(select(Channel).where(Channel.chat_id == chat_id)):
        return await message.answer("⚠️ Bu kanal allaqachon qo'shilgan.")
    session.add(Channel(chat_id=chat_id, title=title[:255], url=url))
    await session.commit()
    subscription_service.reset_cache()
    await state.clear()
    await user_service.log_admin(session, message.from_user.id, "channel_add", chat_id)
    await message.answer(f"✅ <b>{esc(title)}</b> qo'shildi.")
    await _channels(message, session)


# ======================= settings =======================
async def _settings(event, s: AsyncSession):
    lines = [f"{label}: <code>{esc(await get_setting(s, k)) or '—'}</code>" for k, label in akb.SETTING_KEYS.items()]
    await show(event, f"⚙️ <b>SOZLAMALAR</b>\n{LINE}\n" + "\n".join(lines) +
               "\n\n<i>O'zgartirish uchun tugmani bosing.</i>", akb.settings_kb())


@router.callback_query(Adm.filter(F.action == "settings"))
async def settings_menu(cb: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    await _settings(cb, session)
    await cb.answer()


@router.callback_query(AdmSet.filter())
@router.callback_query(Adm.filter(F.action == "set_instagram_url"))
async def setting_ask(cb: CallbackQuery, state: FSMContext, callback_data: AdmSet | Adm):
    key = callback_data.key if isinstance(callback_data, AdmSet) else "instagram_url"
    if key not in akb.SETTING_KEYS:
        return await cb.answer("❌", show_alert=True)
    await state.set_state(AdminInput.setting)
    await state.update_data(key=key)
    await cb.message.answer(f"{akb.SETTING_KEYS[key]} uchun yangi qiymatni yuboring.\n"
                            "<i>Tozalash uchun</i> <code>-</code> <i>yuboring.</i>", reply_markup=akb.cancel())
    await cb.answer()


@router.message(AdminInput.setting, F.text)
async def setting_save(message: Message, state: FSMContext, session: AsyncSession):
    key = (await state.get_data()).get("key")
    if key not in akb.SETTING_KEYS:
        await state.clear()
        return
    value = "" if message.text.strip() == "-" else message.text.strip()[:500]
    if key == "instagram_url" and value and not value.startswith("https://"):
        return await message.answer("⚠️ Havola https:// bilan boshlanishi kerak.")
    await set_setting(session, key, value)
    await state.clear()
    await user_service.log_admin(session, message.from_user.id, "setting", key)
    await message.answer("✅ Saqlandi.")
    await _settings(message, session)


# ======================= broadcast =======================
_broadcast_running = False


@router.callback_query(Adm.filter(F.action == "broadcast"))
async def bc_start(cb: CallbackQuery, state: FSMContext):
    if _broadcast_running:
        return await cb.answer("⏳ Oldingi xabar yuborish hali tugamagan.", show_alert=True)
    await state.set_state(AdminInput.broadcast)
    await show(cb, f"📣 <b>XABAR YUBORISH</b>\n{LINE}\nBarcha foydalanuvchilarga yuboriladigan xabarni yuboring "
                   "(matn, rasm, video — istalgan format).", akb.cancel())
    await cb.answer()


@router.message(AdminInput.broadcast)
async def bc_preview(message: Message, state: FSMContext, session: AsyncSession):
    await state.update_data(bc_chat=message.chat.id, bc_msg=message.message_id)
    await state.set_state(AdminInput.broadcast_confirm)
    total = len(await user_service.all_user_ids(session))
    await message.answer(f"👆 Shu xabar <b>{total}</b> ta foydalanuvchiga yuborilsinmi?",
                         reply_markup=akb.broadcast_confirm())


@router.callback_query(Adm.filter(F.action == "bc_send"), AdminInput.broadcast_confirm)
async def bc_send(cb: CallbackQuery, state: FSMContext, bot: Bot):
    global _broadcast_running
    if _broadcast_running:
        return await cb.answer("⏳ Allaqachon yuborilmoqda.", show_alert=True)
    d = await state.get_data()
    await state.clear()
    _broadcast_running = True
    await show(cb, "🚀 Yuborish boshlandi. Tugagach hisobot keladi.", akb.back_admin())
    await cb.answer()
    asyncio.create_task(run_broadcast(bot, cb.from_user.id, d["bc_chat"], d["bc_msg"]))


async def run_broadcast(bot: Bot, admin_id: int, from_chat: int, msg_id: int) -> None:
    global _broadcast_running
    sent = failed = blocked = 0
    try:
        async with Session() as s:
            ids = await user_service.all_user_ids(s)
            await user_service.log_admin(s, admin_id, "broadcast", f"{len(ids)} users")
        for i, uid in enumerate(ids, 1):
            for _ in range(3):
                try:
                    await bot.copy_message(uid, from_chat, msg_id)
                    sent += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                except TelegramForbiddenError:
                    blocked += 1
                    async with Session() as s:
                        await user_service.mark_blocked(s, uid)
                    break
                except TelegramAPIError:
                    failed += 1
                    break
            await asyncio.sleep(0.05)  # ~20 msg/s, below Telegram's 30/s limit
            if i % 25 == 0:
                await asyncio.sleep(1)
    except Exception:  # noqa: BLE001
        log.exception("Broadcast crashed")
    finally:
        _broadcast_running = False
    try:
        await bot.send_message(admin_id, f"📣 <b>Xabar yuborish yakunlandi</b>\n{LINE}\n✅ Yuborildi: {sent}\n"
                                         f"🚫 Bloklagan: {blocked}\n⚠️ Xato: {failed}")
    except TelegramAPIError:
        pass


@router.message(StateFilter(AddAnime, EditAnime, AdminInput))
async def admin_wrong_input(message: Message):
    await message.answer("⚠️ Kutilgan formatda yuboring yoki ❌ BEKOR QILISH ni bosing.", reply_markup=akb.cancel())
