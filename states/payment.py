from aiogram.fsm.state import State, StatesGroup


class PaymentFlow(StatesGroup):
    receipt = State()
