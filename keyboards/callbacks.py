"""Typed callback data (validated by aiogram, max 64 bytes)."""
from aiogram.filters.callback_data import CallbackData


class Nav(CallbackData, prefix="n"):
    to: str  # home|search|favs|list|profile|premium


class CheckSub(CallbackData, prefix="cs"):
    pass


class Page(CallbackData, prefix="pg"):
    kind: str  # l=list f=favs s=search
    page: int


class AnimeCB(CallbackData, prefix="a"):
    action: str  # open|eps|fav
    id: int
    src: str = "h"  # where to return: h|l|f|s
    page: int = 0


class EpPage(CallbackData, prefix="ep"):
    id: int  # anime id
    page: int
    src: str = "h"
    sp: int = 0  # source page


class EpCB(CallbackData, prefix="e"):
    id: int


class PlanCB(CallbackData, prefix="pl"):
    action: str  # view|pay
    id: int


# ---------------- admin ----------------
class Adm(CallbackData, prefix="ad"):
    action: str


class AdmAnime(CallbackData, prefix="aa"):
    action: str  # view|f|poster|type|pub|eps|addep|del|delok
    id: int
    field: str = ""
    page: int = 0


class AdmEp(CallbackData, prefix="ae"):
    action: str  # ask|ok
    id: int
    anime: int
    page: int = 0


class AdmPage(CallbackData, prefix="ap"):
    kind: str  # anime|pend|hist
    page: int


class AdmPay(CallbackData, prefix="ay"):
    action: str  # view|ok|no
    id: int


class AdmUser(CallbackData, prefix="au"):
    action: str  # grant|revoke|revok|view
    id: int
    days: int = 0


class AdmChan(CallbackData, prefix="ac"):
    action: str  # toggle|del|delok
    id: int


class AdmSet(CallbackData, prefix="as"):
    key: str
