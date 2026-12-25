"""Premium plans and receipt-based payment requests."""

import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.database import get_setting
from database.models import User
from keyboards.admin import payment_actions
from keyboards.callbacks import Nav, PlanCB
from keyboards.main import back_home
from keyboards.premium import cancel_kb, pay_kb, plans_kb
from services import payment_service as pay
from states.payment import PaymentFlow
from utils.helpers import LINE, esc, fmt_dt, money, show

router = Router(name="premium")
log = logging.getLogger(__name__)


async def payment_instructions(s: AsyncSession) -> str:
    """Get payment details from environment or database."""

    card = settings.PAYMENT_CARD or await get_setting(s, "payment_card")
    holder = settings.PAYMENT_HOLDER or await get_setting(s, "payment_holder")
    note = settings.PAYMENT_NOTE or await get_setting(s, "payment_note")

    if not card:
        return (
            "⚠️ <i>To'lov rekvizitlari hali sozlanmagan. "
            "Administrator bilan bog'laning.</i>"
        )

    out = f"💳 Karta: <code>{esc(card)}</code>"

    if holder:
        out += f"\n👤 Karta egasi: <b>{esc(holder)}</b>"

    if note:
        out += f"\n📝 Izoh: <b>{esc(note)}</b>"

    return out


@router.callback_query(Nav.filter(F.to == "premium"))
async def premium_home(
    cb: CallbackQuery,
    session: AsyncSession,
    db_user: User,
    state: FSMContext,
):
    await state.set_state(None)

    plans = await pay.plans(session)

    status = (
        f"✅ Sizda PREMIUM faol: <b>{fmt_dt(db_user.premium_until)}</b> gacha\n"
        "<i>Yangi tarif sotib olsangiz, muddat ustiga qo'shiladi.</i>\n\n"
        if db_user.is_premium
        else ""
    )

    lines = "\n".join(
        f"💎 <b>{p.name}</b> — {money(p.price)} / {p.days} kun"
        for p in plans
    )

    if not plans:
        lines = "⚠️ Hozircha tariflar mavjud emas. Admin bilan bog'laning."

    text = (
        f"💎 <b>ANIMEDYA PREMIUM</b>\n{LINE}\n"
        f"{status}"
        "✨ Premium imkoniyatlar:\n"
        "• Barcha 💎 premium animelarga kirish\n"
        "• Yangi qismlarni birinchilardan ko'rish\n"
        "• Loyihani qo'llab-quvvatlash ❤️\n"
        f"{LINE}\n"
        f"{lines}\n\n"
        "Tarifni tanlang 👇"
    )

    await show(cb, text, plans_kb(plans))
    await cb.answer()


@router.callback_query(PlanCB.filter(F.action == "view"))
async def plan_view(
    cb: CallbackQuery,
    callback_data: PlanCB,
    session: AsyncSession,
):
    plan = await pay.get_plan(session, callback_data.id)

    if not plan:
        return await cb.answer(
            "❌ Tarif topilmadi.",
            show_alert=True,
        )

    instructions = await payment_instructions(session)

    text = (
        f"💎 <b>{plan.name}</b>\n"
        f"{LINE}\n"
        f"💰 Narxi: <b>{money(plan.price)}</b>\n"
        f"⏳ Muddati: <b>{plan.days} kun</b>\n"
        f"{LINE}\n"
        "<b>To'lov tartibi:</b>\n"
        f"1️⃣ Quyidagi rekvizitga <b>{money(plan.price)}</b> o'tkazing\n"
        "2️⃣ To'lov chekini (skrinshot) <b>rasm</b> ko'rinishida yuboring\n"
        "3️⃣ Admin tekshirgach, premium avtomatik faollashadi\n\n"
        f"{instructions}"
    )

    await show(cb, text, pay_kb(plan.id))
    await cb.answer()


@router.callback_query(PlanCB.filter(F.action == "pay"))
async def plan_pay(
    cb: CallbackQuery,
    callback_data: PlanCB,
    session: AsyncSession,
    db_user: User,
    state: FSMContext,
):
    plan = await pay.get_plan(session, callback_data.id)

    if not plan:
        return await cb.answer(
            "❌ Tarif topilmadi.",
            show_alert=True,
        )

    # Muhim: avval .env, keyin ma'lumotlar bazasi tekshiriladi.
    card = settings.PAYMENT_CARD or await get_setting(
        session,
        "payment_card",
    )

    if not card:
        return await cb.answer(
            "⚠️ To'lov hali sozlanmagan. Admin bilan bog'laning.",
            show_alert=True,
        )

    if await pay.user_pending(session, db_user.id):
        return await cb.answer(
            "⏳ Sizda tekshirilayotgan so'rov bor. Admin javobini kuting.",
            show_alert=True,
        )

    await state.set_state(PaymentFlow.receipt)
    await state.update_data(plan_id=plan.id)

    await show(
        cb,
        f"📸 <b>{plan.name}</b> uchun to'lov chekini "
        "<b>rasm</b> sifatida yuboring.",
        cancel_kb(),
    )

    await cb.answer()


@router.message(PaymentFlow.receipt, F.photo)
async def receipt(
    message: Message,
    session: AsyncSession,
    db_user: User,
    state: FSMContext,
    bot: Bot,
):
    data = await state.get_data()
    plan_id = data.get("plan_id", 0)

    plan = await pay.get_plan(session, plan_id)

    await state.set_state(None)

    if not plan:
        return await message.answer(
            "❌ Tarif topilmadi. Qaytadan urinib ko'ring.",
            reply_markup=back_home(),
        )

    if await pay.user_pending(session, db_user.id):
        return await message.answer(
            "⏳ Sizda allaqachon kutilayotgan so'rov bor.",
            reply_markup=back_home(),
        )

    p = await pay.create(
        session,
        db_user.id,
        plan,
        message.photo[-1].file_id,
    )

    await message.answer(
        f"✅ <b>So'rov #{p.id} qabul qilindi!</b>\n\n"
        f"💎 Tarif: {plan.name}\n"
        f"💰 Summa: {money(plan.price)}\n"
        "⏳ Holat: Kutilmoqda\n\n"
        "Admin tasdiqlashi bilan sizga xabar beramiz.",
        reply_markup=back_home(),
    )

    caption = (
        f"💳 <b>Yangi to'lov so'rovi #{p.id}</b>\n"
        f"{LINE}\n"
        f"👤 {esc(db_user.first_name)} "
        f"{('@' + esc(db_user.username)) if db_user.username else ''}\n"
        f"🆔 <code>{db_user.id}</code>\n"
        f"💎 {plan.name} · {money(plan.price)} · {plan.days} kun"
    )

    for admin_id in settings.admin_ids:
        try:
            await bot.send_photo(
                admin_id,
                p.receipt_file_id,
                caption=caption,
                reply_markup=payment_actions(p.id, True),
            )
        except TelegramAPIError as e:
            log.warning(
                "Cannot notify admin %s: %s",
                admin_id,
                e,
            )


@router.message(PaymentFlow.receipt)
async def receipt_wrong(message: Message):
    await message.answer(
        "📸 Iltimos, chekni <b>rasm</b> ko'rinishida yuboring.",
        reply_markup=cancel_kb(),
    )