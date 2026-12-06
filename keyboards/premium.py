from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from database.models import SubscriptionPlan
from keyboards.callbacks import Nav, PlanCB
from keyboards.main import home_btn, kb
from utils.helpers import money


def plans_kb(plans: list[SubscriptionPlan]) -> InlineKeyboardMarkup:
    rows = [[B(text=f"💎 {p.name} — {money(p.price)}", callback_data=PlanCB(action="view", id=p.id).pack())]
            for p in plans]
    rows.append([home_btn()])
    return kb(*rows)


def pay_kb(plan_id: int) -> InlineKeyboardMarkup:
    return kb([B(text="📸 CHEKNI YUBORISH", callback_data=PlanCB(action="pay", id=plan_id).pack())],
              [B(text="🔙 ORQAGA", callback_data=Nav(to="premium").pack()), home_btn()])


def cancel_kb() -> InlineKeyboardMarkup:
    return kb([B(text="❌ BEKOR QILISH", callback_data=Nav(to="premium").pack())])
