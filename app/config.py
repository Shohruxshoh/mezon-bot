from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = ""
    webapp_url: str = "http://localhost:8000"  # HTTPS manzil (Telegram talab qiladi)
    admin_ids: Annotated[list[int], NoDecode] = []
    admin_chat_id: int | None = None  # buyurtma va cheklar keladigan guruh
    secret_key: str = "change-me"
    database_url: str = f"sqlite+aiosqlite:///{(ROOT / 'data' / 'mezon.db').as_posix()}"
    media_dir: Path = ROOT / "media"
    dev_mode: bool = False  # brauzerda Telegram'siz sinash uchun (X-Dev-User sarlavhasi)
    run_bot: bool = True
    tz_offset_hours: int = 5  # Toshkent
    # Pullik video (obuna). Hozircha o'chiq: videolar cheklovsiz bepul, obuna hech qayerda ko'rinmaydi.
    # Yoqish uchun .env ga SUBSCRIPTIONS=1 yozing.
    subscriptions: bool = False
    ffmpeg_bin: str = "ffmpeg"  # videolarni siqish uchun (Docker image ichida bor)

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _split_ids(cls, v):
        if isinstance(v, str):
            return [int(x) for x in v.replace(";", ",").split(",") if x.strip()]
        if isinstance(v, int):
            return [v]
        return v

    @field_validator("admin_chat_id", mode="before")
    @classmethod
    def _empty_none(cls, v):
        return None if v in ("", None) else v


settings = Settings()

# Kitob va sotuv ma'lumotlari (admin paneldagi sozlamalar uchun boshlang'ich qiymatlar)
DEFAULT_SETTINGS = {
    "book_price": "100000",
    "contact_telegram": "@mezon_kitoblari",
    "contact_phone": "+998 91 082 48 82",
    "instagram": "@mezon_kitoblari",
    # 1 = botdan foydalanish uchun Telegram kanalga obuna majburiy (bot kanalda admin bo'lishi kerak)
    "require_follow": "1",
    "free_videos_per_month": "3",
    "price_1m": "29000",
    "price_3m": "75000",
    "price_12m": "240000",
    "card_number": "8600 0000 0000 0000",
    "card_holder": "F.I.O.",
}

PLANS = {"1m": 1, "3m": 3, "12m": 12}
PLAN_NAMES = {"1m": "1 oylik", "3m": "3 oylik", "12m": "Yillik"}

REGIONS = [
    "Toshkent shahri",
    "Toshkent viloyati",
    "Andijon viloyati",
    "Buxoro viloyati",
    "Farg'ona viloyati",
    "Jizzax viloyati",
    "Xorazm viloyati",
    "Namangan viloyati",
    "Navoiy viloyati",
    "Qashqadaryo viloyati",
    "Samarqand viloyati",
    "Sirdaryo viloyati",
    "Surxondaryo viloyati",
    "Qoraqalpog'iston Respublikasi",
]
