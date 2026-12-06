from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from database.models import Payment, PaymentStatus, SubscriptionPlan, User
from services.premium_service import extend
from utils.timeutil import now

PAGE = 8


async def plans(s: AsyncSession) -> list[SubscriptionPlan]:
    return list(await s.scalars(select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True))
                                .order_by(SubscriptionPlan.days)))


async def get_plan(s: AsyncSession, plan_id: int) -> SubscriptionPlan | None:
    plan = await s.get(SubscriptionPlan, plan_id)
    return plan if plan and plan.is_active else None


async def user_pending(s: AsyncSession, user_id: int) -> Payment | None:
    return await s.scalar(select(Payment).where(Payment.user_id == user_id, Payment.status == PaymentStatus.PENDING))


async def create(s: AsyncSession, user_id: int, plan: SubscriptionPlan, receipt_file_id: str) -> Payment:
    p = Payment(user_id=user_id, plan_id=plan.id, amount=plan.price, days=plan.days, receipt_file_id=receipt_file_id)
    s.add(p)
    await s.commit()
    return p


async def get(s: AsyncSession, payment_id: int) -> Payment | None:
    return await s.scalar(select(Payment).options(selectinload(Payment.user), selectinload(Payment.plan))
                          .where(Payment.id == payment_id).execution_options(populate_existing=True))


async def page(s: AsyncSession, status: PaymentStatus | None, page_no: int) -> tuple[list[Payment], int]:
    cond = (Payment.status == status,) if status else (Payment.status != PaymentStatus.PENDING,)
    total = await s.scalar(select(func.count(Payment.id)).where(*cond)) or 0
    rows = await s.scalars(select(Payment).options(selectinload(Payment.user), selectinload(Payment.plan))
                           .where(*cond).order_by(Payment.created_at.desc()).offset(page_no * PAGE).limit(PAGE))
    return list(rows), total


async def _claim(s: AsyncSession, payment_id: int, admin_id: int, status: PaymentStatus) -> bool:
    """Atomic PENDING -> status transition. Only one admin/click can win."""
    res = await s.execute(update(Payment)
                          .where(Payment.id == payment_id, Payment.status == PaymentStatus.PENDING)
                          .values(status=status, admin_id=admin_id, processed_at=now()))
    return res.rowcount == 1


async def approve(s: AsyncSession, payment_id: int, admin_id: int) -> Payment | None:
    if not await _claim(s, payment_id, admin_id, PaymentStatus.APPROVED):
        await s.rollback()
        return None
    pay = await s.get(Payment, payment_id)
    user = await s.get(User, pay.user_id)
    extend(user, pay.days)
    await s.commit()  # status change + premium in one transaction
    return await get(s, payment_id)


async def reject(s: AsyncSession, payment_id: int, admin_id: int) -> Payment | None:
    if not await _claim(s, payment_id, admin_id, PaymentStatus.REJECTED):
        await s.rollback()
        return None
    await s.commit()
    return await get(s, payment_id)


async def expire_old(s: AsyncSession) -> list[tuple[int, int]]:
    """Mark stale pending requests EXPIRED. Returns (payment_id, user_id)."""
    limit = now() - timedelta(hours=settings.PAYMENT_EXPIRE_HOURS)
    rows = list(await s.scalars(select(Payment).where(Payment.status == PaymentStatus.PENDING,
                                                      Payment.created_at < limit)))
    for p in rows:
        p.status, p.processed_at = PaymentStatus.EXPIRED, now()
    if rows:
        await s.commit()
    return [(p.id, p.user_id) for p in rows]


STATUS_LABEL = {
    PaymentStatus.PENDING: "⏳ Kutilmoqda",
    PaymentStatus.APPROVED: "✅ Tasdiqlangan",
    PaymentStatus.REJECTED: "❌ Rad etilgan",
    PaymentStatus.EXPIRED: "⌛ Muddati o'tgan",
}
