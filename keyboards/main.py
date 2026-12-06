from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from database.models import Channel
from keyboards.callbacks import CheckSub, Nav


def kb(*rows: list[B]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r for r in rows if r])


def home_btn() -> B:
    return B(text="🏠 BOSH MENYU", callback_data=Nav(to="home").pack())


def main_menu(is_admin: bool = False) -> InlineKeyboardMarkup:
    n = lambda t, to: B(text=t, callback_data=Nav(to=to).pack())  # noqa: E731
    rows = [
        [n("🔍 ANIME QIDIRISH", "search")],
        [n("❤️ SEVIMLILAR", "favs"), n("📚 ANIME RO'YXATI", "list")],
        [n("👤 MENING PROFILIM", "profile"), n("💎 ANIMEDYA PREMIUM", "premium")],
    ]
    if is_admin:
        rows.append([B(text="👑 ADMIN PANEL", callback_data="ad:menu")])
    return kb(*rows)


def back_home() -> InlineKeyboardMarkup:
    return kb([home_btn()])


def subscription_kb(channels: list[Channel], instagram_url: str) -> InlineKeyboardMarkup:
    rows = []
    for i, ch in enumerate(channels, 1):
        if ch.url:
            rows.append([B(text=f"📢 {i}-KANALGA OBUNA", url=ch.url)])
    if instagram_url.startswith("http"):
        rows.append([B(text="📸 INSTAGRAM", url=instagram_url)])
    rows.append([B(text="✅ OBUNANI TEKSHIRISH", callback_data=CheckSub().pack())])
    return kb(*rows)


def pager(make, page: int, total: int, size: int) -> list[B]:
    """Prev / counter / next row. make(page)->callback string."""
    pages = max(1, -(-total // size))
    if pages <= 1:
        return []
    row = [B(text="⬅️", callback_data=make(page - 1))] if page > 0 else []
    row.append(B(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        row.append(B(text="➡️", callback_data=make(page + 1)))
    return row
