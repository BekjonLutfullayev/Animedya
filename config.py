"""ANIMEDYA configuration (environment based)."""
from functools import cached_property

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    BOT_TOKEN: str = Field(..., min_length=10)
    DATABASE_URL: str = "sqlite+aiosqlite:///./animedya.db"
    ADMIN_IDS: str = ""  # comma separated: 123,456

    # Mandatory subscription (seeded into DB on first start; later managed from admin panel)
    CHANNEL_1: str = ""  # @username or -100xxxxxxxxxx
    CHANNEL_1_URL: str = ""
    CHANNEL_2: str = ""
    CHANNEL_2_URL: str = ""
    INSTAGRAM_URL: str = "https://instagram.com/"

    # Payment instructions defaults (admin can change in ⚙️ SOZLAMALAR)
    PAYMENT_CARD: str = ""
    PAYMENT_HOLDER: str = ""
    PAYMENT_NOTE: str = ""

    # Optional private storage channel for episode videos (-100xxxxxxxxxx)
    STORAGE_CHANNEL_ID: int | None = None

    PROTECT_CONTENT: bool = True
    THROTTLE_SECONDS: float = 0.7
    PAYMENT_EXPIRE_HOURS: int = 72
    TIMEZONE_OFFSET_HOURS: int = 5  # Asia/Tashkent
    LOG_LEVEL: str = "INFO"
    BOT_USERNAME: str = "Animedya_uz_bot"

    @cached_property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.ADMIN_IDS.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()}


settings = Settings()
