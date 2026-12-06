from datetime import timedelta

from database.models import AnimeType, PaymentStatus, User
from services import anime_service as svc
from services import payment_service as pay
from services import premium_service, user_service
from utils.timeutil import now


async def _user(s, uid=10):
    u = User(id=uid, first_name="Test")
    s.add(u)
    await s.commit()
    return u


async def _anime(s, code="125", t=AnimeType.NORMAL):
    return await svc.create(s, title=f"Naruto {code}", code=code, description="d", genre="Action",
                            year=2002, total_episodes=3, type=t)


async def test_seed_plans(session):
    plans = await pay.plans(session)
    assert [(p.price, p.days) for p in plans] == [(5000, 7), (15000, 30)]


async def test_anime_unique_code_and_search(session):
    assert await _anime(session)
    assert await _anime(session) is None  # duplicate code rejected
    assert (await svc.by_code(session, " 125 ")).title == "Naruto 125"
    items, total = await svc.search(session, "naru")
    assert total == 1 and items[0].code == "125"
    items, total = await svc.search(session, "%")
    assert total == 0


async def test_episodes_and_watch(session):
    u, a = await _user(session), await _anime(session)
    e1 = await svc.add_episode(session, a.id, 1, "f1", "video", None)
    assert await svc.add_episode(session, a.id, 1, "dup", "video", None) is None
    assert await svc.next_number(session, a.id) == 2
    e2 = await svc.add_episode(session, a.id, 2, "f2", "video", "Ikkinchi")
    assert (await svc.neighbor(session, e1, 1)).id == e2.id
    assert await svc.neighbor(session, e1, -1) is None
    await svc.record_watch(session, u.id, e1)
    await svc.record_watch(session, u.id, e1)
    assert (await user_service.profile_counts(session, u.id))[0] == 1
    assert await svc.delete_anime(session, a.id)
    assert await svc.episode_count(session, a.id) == 0


async def test_favorites_toggle(session):
    u, a = await _user(session), await _anime(session)
    assert await svc.toggle_favorite(session, u.id, a.id) is True
    assert await svc.toggle_favorite(session, u.id, a.id) is False
    await svc.toggle_favorite(session, u.id, a.id)
    items, total = await svc.favorites_page(session, u.id, 0)
    assert total == 1 and items[0].id == a.id


async def test_premium_extend_and_expire(session):
    u = await _user(session)
    await premium_service.grant(session, u.id, 7)
    first = u.premium_until
    await premium_service.grant(session, u.id, 30)
    assert u.premium_until - first == timedelta(days=30)
    u.premium_until = now() - timedelta(seconds=1)
    await session.commit()
    assert not u.is_premium
    assert await premium_service.expire_premiums(session) == [u.id]


async def test_payment_approve_once(session):
    u = await _user(session)
    plan = (await pay.plans(session))[0]
    p = await pay.create(session, u.id, plan, "photo")
    assert (await pay.user_pending(session, u.id)).id == p.id
    approved = await pay.approve(session, p.id, admin_id=1)
    assert approved and approved.status == PaymentStatus.APPROVED
    assert await pay.approve(session, p.id, admin_id=1) is None  # no double processing
    assert await pay.reject(session, p.id, admin_id=1) is None
    await session.refresh(u)
    assert u.is_premium


async def test_payment_expire(session):
    u = await _user(session)
    plan = (await pay.plans(session))[1]
    p = await pay.create(session, u.id, plan, "photo")
    p.created_at = now() - timedelta(days=10)
    await session.commit()
    assert await pay.expire_old(session) == [(p.id, u.id)]
    assert await pay.approve(session, p.id, 1) is None


async def test_stats(session):
    await _user(session)
    await _anime(session, "1")
    await _anime(session, "2", AnimeType.PREMIUM)
    st = await user_service.stats(session)
    assert st["users"] == 1 and st["normal"] == 1 and st["premium_anime"] == 1
