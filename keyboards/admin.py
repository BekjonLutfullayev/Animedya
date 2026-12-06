from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from database.models import Anime, Channel, Episode, Payment
from keyboards.callbacks import Adm, AdmAnime, AdmChan, AdmEp, AdmPage, AdmPay, AdmSet, AdmUser
from keyboards.main import kb, pager
from services.anime_service import EP_PAGE, PAGE_SIZE
from services.payment_service import PAGE as PAY_PAGE
from utils.helpers import clip, money


def a(text: str, action: str) -> B:
    return B(text=text, callback_data=Adm(action=action).pack())


def admin_menu() -> InlineKeyboardMarkup:
    return kb(
        [a("📊 STATISTIKA", "stats")],
        [a("➕ ODDIY ANIME QO'SHISH", "add_normal"), a("💎 PREMIUM ANIME QO'SHISH", "add_premium")],
        [a("✏️ ANIMENI TAHRIRLASH", "edit"), a("🗑 ANIMENI O'CHIRISH", "delete")],
        [a("📺 QISM QO'SHISH", "add_ep"), a("📋 BARCHA ANIMELAR", "all")],
        [a("📢 OBUNA KANALLARI", "channels"), a("💳 PREMIUM TO'LOVLAR", "payments")],
        [a("👥 FOYDALANUVCHILAR", "users"), a("📣 XABAR YUBORISH", "broadcast")],
        [a("⚙️ SOZLAMALAR", "settings")],
        [B(text="🏠 BOT MENYUSI", callback_data="n:home")],
    )


def back_admin() -> InlineKeyboardMarkup:
    return kb([a("🔙 ADMIN PANEL", "menu")])


def cancel() -> InlineKeyboardMarkup:
    return kb([a("❌ BEKOR QILISH", "cancel")])


def skip_cancel() -> InlineKeyboardMarkup:
    return kb([a("⏭ O'TKAZIB YUBORISH", "skip")], [a("❌ BEKOR QILISH", "cancel")])


def confirm_save() -> InlineKeyboardMarkup:
    return kb([a("✅ SAQLASH", "save"), a("❌ BEKOR QILISH", "cancel")])


def anime_admin_kb(anime: Anime) -> InlineKeyboardMarkup:
    f = lambda t, field: B(text=t, callback_data=AdmAnime(action="f", id=anime.id, field=field).pack())  # noqa: E731
    x = lambda t, act: B(text=t, callback_data=AdmAnime(action=act, id=anime.id).pack())  # noqa: E731
    return kb(
        [f("✏️ Nomi", "title"), f("🔢 Kodi", "code"), f("📝 Tavsif", "description")],
        [f("🎭 Janr", "genre"), f("📅 Yil", "year"), f("🎞 Qismlar soni", "total_episodes")],
        [x("🖼 Poster", "poster"), x("💎/🆓 Turi", "type"), x("👁 Nashr", "pub")],
        [x("📺 Qismlar", "eps"), x("➕ Qism qo'shish", "addep")],
        [x("🗑 ANIMENI O'CHIRISH", "del")],
        [a("🔙 ADMIN PANEL", "menu")],
    )


def confirm_delete_anime(anime_id: int) -> InlineKeyboardMarkup:
    return kb([B(text="✅ HA, O'CHIRISH", callback_data=AdmAnime(action="delok", id=anime_id).pack()),
               B(text="❌ YO'Q", callback_data=AdmAnime(action="view", id=anime_id).pack())])


def admin_anime_list(items: list[Anime], page: int, total: int) -> InlineKeyboardMarkup:
    rows = [[B(text=f"{'💎' if x.is_premium else '🎬'}{'' if x.is_published else '🚫'} {clip(x.title, 35)} · #{x.code}",
               callback_data=AdmAnime(action="view", id=x.id).pack())] for x in items]
    rows.append(pager(lambda p: AdmPage(kind="anime", page=p).pack(), page, total, PAGE_SIZE))
    rows.append([a("🔙 ADMIN PANEL", "menu")])
    return kb(*rows)


def episodes_admin(anime_id: int, eps: list[Episode], page: int, total: int) -> InlineKeyboardMarkup:
    rows = [[B(text=f"🗑 {e.number}-qism{(' · ' + clip(e.title, 25)) if e.title else ''}",
               callback_data=AdmEp(action="ask", id=e.id, anime=anime_id, page=page).pack())] for e in eps]
    rows.append(pager(lambda p: AdmAnime(action="eps", id=anime_id, page=p).pack(), page, total, EP_PAGE))
    rows.append([B(text="➕ Qism qo'shish", callback_data=AdmAnime(action="addep", id=anime_id).pack()),
                 B(text="🔙 Animega", callback_data=AdmAnime(action="view", id=anime_id).pack())])
    return kb(*rows)


def confirm_delete_ep(ep: Episode, page: int) -> InlineKeyboardMarkup:
    return kb([B(text="✅ HA, O'CHIRISH", callback_data=AdmEp(action="ok", id=ep.id, anime=ep.anime_id, page=page).pack()),
               B(text="❌ YO'Q", callback_data=AdmAnime(action="eps", id=ep.anime_id, page=page).pack())])


def finish_upload() -> InlineKeyboardMarkup:
    return kb([a("✅ TUGATISH", "cancel")])


def payments_menu(pending: int) -> InlineKeyboardMarkup:
    return kb([B(text=f"⏳ KUTILAYOTGANLAR ({pending})", callback_data=AdmPage(kind="pend", page=0).pack())],
              [B(text="📜 TO'LOVLAR TARIXI", callback_data=AdmPage(kind="hist", page=0).pack())],
              [a("🎁 PREMIUM BERISH / OLISH", "users")],
              [a("🔙 ADMIN PANEL", "menu")])


def payments_list(items: list[Payment], kind: str, page: int, total: int) -> InlineKeyboardMarkup:
    icon = {"PENDING": "⏳", "APPROVED": "✅", "REJECTED": "❌", "EXPIRED": "⌛"}
    rows = [[B(text=f"{icon[p.status.value]} #{p.id} · {p.user_id} · {money(p.amount)}",
               callback_data=AdmPay(action="view", id=p.id).pack())] for p in items]
    rows.append(pager(lambda x: AdmPage(kind=kind, page=x).pack(), page, total, PAY_PAGE))
    rows.append([a("🔙 TO'LOVLAR", "payments")])
    return kb(*rows)


def payment_actions(payment_id: int, pending: bool) -> InlineKeyboardMarkup:
    rows = []
    if pending:
        rows.append([B(text="✅ TASDIQLASH", callback_data=AdmPay(action="ok", id=payment_id).pack()),
                     B(text="❌ RAD ETISH", callback_data=AdmPay(action="no", id=payment_id).pack())])
    rows.append([a("🔙 TO'LOVLAR", "payments")])
    return kb(*rows)


def user_actions(user_id: int, is_premium: bool) -> InlineKeyboardMarkup:
    g = lambda d: B(text=f"+{d} kun", callback_data=AdmUser(action="grant", id=user_id, days=d).pack())  # noqa: E731
    rows = [[g(7), g(30), g(90)],
            [B(text="✍️ Boshqa muddat", callback_data=AdmUser(action="custom", id=user_id).pack())]]
    if is_premium:
        rows.append([B(text="🚫 PREMIUMNI OLISH", callback_data=AdmUser(action="revoke", id=user_id).pack())])
    rows.append([a("🔍 BOSHQA FOYDALANUVCHI", "users"), a("🔙 ADMIN", "menu")])
    return kb(*rows)


def confirm_revoke(user_id: int) -> InlineKeyboardMarkup:
    return kb([B(text="✅ HA", callback_data=AdmUser(action="revok", id=user_id).pack()),
               B(text="❌ YO'Q", callback_data=AdmUser(action="view", id=user_id).pack())])


def channels_kb(channels: list[Channel]) -> InlineKeyboardMarkup:
    rows = [[B(text=f"{'🟢' if c.is_active else '⚪️'} {clip(c.title or c.chat_id, 30)}",
               callback_data=AdmChan(action="toggle", id=c.id).pack()),
             B(text="🗑", callback_data=AdmChan(action="del", id=c.id).pack())] for c in channels]
    rows.append([a("➕ KANAL QO'SHISH", "chan_add")])
    rows.append([a("📸 INSTAGRAM HAVOLASI", "set_instagram_url")])
    rows.append([a("🔙 ADMIN PANEL", "menu")])
    return kb(*rows)


def confirm_delete_channel(cid: int) -> InlineKeyboardMarkup:
    return kb([B(text="✅ HA, O'CHIRISH", callback_data=AdmChan(action="delok", id=cid).pack()),
               a("❌ YO'Q", "channels")])


SETTING_KEYS = {
    "payment_card": "💳 Karta raqami",
    "payment_holder": "👤 Karta egasi",
    "payment_note": "📝 Qo'shimcha izoh",
    "instagram_url": "📸 Instagram havolasi",
}


def settings_kb() -> InlineKeyboardMarkup:
    rows = [[B(text=label, callback_data=AdmSet(key=k).pack())] for k, label in SETTING_KEYS.items()]
    rows.append([a("🔙 ADMIN PANEL", "menu")])
    return kb(*rows)


def broadcast_confirm() -> InlineKeyboardMarkup:
    return kb([a("✅ YUBORISH", "bc_send"), a("❌ BEKOR QILISH", "cancel")])
