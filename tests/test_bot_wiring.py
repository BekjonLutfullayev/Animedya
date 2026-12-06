"""Imports every module and builds the dispatcher (catches wiring/callback errors)."""
from keyboards.callbacks import AdmAnime, AdmEp, AdmPay, AdmUser, AnimeCB, EpPage


def test_dispatcher_builds():
    from bot import build_dispatcher
    dp = build_dispatcher()
    assert len(dp.sub_routers) == 8


def test_callback_sizes():
    for cb in (AnimeCB(action="open", id=99999999, src="s", page=999), EpPage(id=99999999, page=999, src="s", sp=999),
               AdmAnime(action="f", id=99999999, field="total_episodes", page=999),
               AdmEp(action="ok", id=99999999, anime=99999999, page=999), AdmPay(action="ok", id=99999999),
               AdmUser(action="grant", id=9999999999, days=90)):
        assert len(cb.pack().encode()) <= 64
