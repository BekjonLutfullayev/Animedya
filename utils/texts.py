from database.models import Anime, User
from services.anime_service import type_label
from utils.helpers import LINE, clip, esc, fmt_dt

WELCOME = ("🌌 <b>ANIMEDYA</b> ga xush kelibsiz!\n"
           f"{LINE}\n"
           "🎬 Eng sara animelar — o'zbek tilida, bir joyda.\n"
           "⚡️ Tezkor qidiruv · 📺 Qulay qismlar · 💎 Premium kontent")


def main_text(user: User) -> str:
    badge = "💎 PREMIUM" if user.is_premium else "🆓 ODDIY"
    return (f"🌌 <b>ANIMEDYA</b> · Bosh menyu\n{LINE}\n"
            f"👋 Salom, <b>{esc(user.first_name) or 'anime ixlosmandi'}</b>!\n"
            f"🔐 Status: {badge}\n\n"
            "Anime kodi yoki nomini yozib yuboring yoki bo'limni tanlang 👇")


def anime_caption(a: Anime, uploaded: int, limit: int = 1000) -> str:
    head = (f"🎬 <b>{esc(a.title)}</b>\n{LINE}\n"
            f"🔢 Kod: <code>{esc(a.code)}</code>\n"
            f"🎭 Janr: {esc(a.genre) or '—'}\n"
            f"📅 Yil: {a.year or '—'}\n"
            f"🎞 Qismlar: {uploaded}/{max(a.total_episodes, uploaded)}\n"
            f"🔐 Turi: {type_label(a.type)}\n{LINE}\n")
    return head + "📝 " + esc(clip(a.description or "Tavsif mavjud emas.", max(50, limit - len(head))))


def profile_text(u: User, watched: int, favs: int) -> str:
    prem = (f"💎 <b>PREMIUM</b>\n⏳ Tugash sanasi: <b>{fmt_dt(u.premium_until)}</b>"
            if u.is_premium else "🆓 <b>ODDIY</b>\n⏳ Tugash sanasi: —")
    return (f"👤 <b>MENING PROFILIM</b>\n{LINE}\n"
            f"🆔 ID: <code>{u.id}</code>\n"
            f"📛 Username: {('@' + esc(u.username)) if u.username else '—'}\n"
            f"👋 Ism: {esc(u.first_name) or '—'}\n"
            f"📅 Ro'yxatdan o'tgan: {fmt_dt(u.created_at, False)}\n"
            f"{LINE}\n"
            f"📺 Ko'rilgan qismlar: <b>{watched}</b>\n"
            f"❤️ Sevimlilar: <b>{favs}</b>\n"
            f"🔐 Status: {prem}")
