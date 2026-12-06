from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from database.models import Anime, Episode
from keyboards.callbacks import AnimeCB, EpCB, EpPage, Nav, Page
from keyboards.main import home_btn, kb, pager
from services.anime_service import EP_PAGE, PAGE_SIZE
from utils.helpers import clip

BACK_TO = {"l": "list", "f": "favs", "s": "search", "h": "home"}


def anime_list_kb(items: list[Anime], kind: str, page: int, total: int) -> InlineKeyboardMarkup:
    rows = [[B(text=f"{'💎' if a.is_premium else '🎬'} {clip(a.title, 40)} · #{a.code}",
               callback_data=AnimeCB(action="open", id=a.id, src=kind, page=page).pack())] for a in items]
    rows.append(pager(lambda p: Page(kind=kind, page=p).pack(), page, total, PAGE_SIZE))
    if kind == "s":
        rows.append([B(text="🔍 YANGI QIDIRUV", callback_data=Nav(to="search").pack())])
    rows.append([home_btn()])
    return kb(*rows)


def back_from_card(src: str, page: int) -> B:
    if src in ("l", "f", "s"):
        return B(text="🔙 ORQAGA", callback_data=Page(kind=src, page=page).pack())
    return B(text="🔙 ORQAGA", callback_data=Nav(to="home").pack())


def anime_card_kb(anime: Anime, is_fav: bool, src: str, page: int) -> InlineKeyboardMarkup:
    return kb(
        [B(text="▶️ QISMLARNI KO'RISH", callback_data=EpPage(id=anime.id, page=0, src=src, sp=page).pack())],
        [B(text="💔 SEVIMLILARDAN O'CHIRISH" if is_fav else "❤️ SEVIMLILARGA QO'SHISH",
           callback_data=AnimeCB(action="fav", id=anime.id, src=src, page=page).pack())],
        [back_from_card(src, page), home_btn()],
    )


def episodes_kb(anime: Anime, eps: list[Episode], page: int, total: int, src: str, sp: int) -> InlineKeyboardMarkup:
    rows, row = [], []
    for ep in eps:
        row.append(B(text=str(ep.number), callback_data=EpCB(id=ep.id).pack()))
        if len(row) == 5:
            rows.append(row)
            row = []
    rows.append(row)
    rows.append(pager(lambda p: EpPage(id=anime.id, page=p, src=src, sp=sp).pack(), page, total, EP_PAGE))
    rows.append([B(text="🔙 ANIMEGA", callback_data=AnimeCB(action="open", id=anime.id, src=src, page=sp).pack()),
                 home_btn()])
    return kb(*rows)


def episode_nav_kb(ep: Episode, prev: Episode | None, nxt: Episode | None) -> InlineKeyboardMarkup:
    nav = []
    if prev:
        nav.append(B(text=f"⏮ {prev.number}-qism", callback_data=EpCB(id=prev.id).pack()))
    if nxt:
        nav.append(B(text=f"{nxt.number}-qism ⏭", callback_data=EpCB(id=nxt.id).pack()))
    page = (ep.number - 1) // EP_PAGE if ep.number > 0 else 0
    return kb(nav, [B(text="📺 BARCHA QISMLAR", callback_data=EpPage(id=ep.anime_id, page=page).pack())])


__all__ = ["anime_list_kb", "anime_card_kb", "episodes_kb", "episode_nav_kb", "BACK_TO"]
