from aiogram.fsm.state import State, StatesGroup


class AddAnime(StatesGroup):
    title = State()
    code = State()
    poster = State()
    description = State()
    genre = State()
    year = State()
    episodes = State()
    confirm = State()


class EditAnime(StatesGroup):
    pick = State()      # waiting anime code (purpose stored in data)
    field = State()     # waiting new value for a field
    poster = State()


class Episodes(StatesGroup):
    upload = State()


class Search(StatesGroup):
    query = State()


class AdminInput(StatesGroup):
    user_id = State()
    custom_days = State()
    channel = State()
    setting = State()
    broadcast = State()
    broadcast_confirm = State()
