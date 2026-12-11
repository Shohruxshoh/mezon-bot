from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from ..config import settings

bot: Bot | None = (
    Bot(settings.bot_token, default=DefaultBotProperties(parse_mode="HTML")) if settings.bot_token else None
)
dp = Dispatcher(storage=MemoryStorage())
info = {"username": ""}  # ishga tushganda get_me() dan to'ldiriladi


def webapp_url(route: str = "") -> str:
    base = settings.webapp_url.rstrip("/") + "/"
    return base + (f"#/{route.lstrip('/')}" if route else "")
