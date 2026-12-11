"""Majburiy obuna: Telegram kanal (bot tekshiradi) va Instagram (faqat havola).

Telegram kanal a'zoligini bot `getChatMember` orqali tekshiradi. Buning uchun bot kanalga
**admin** qilib qo'shilgan bo'lishi kerak. Instagram obunasini tekshiradigan ochiq API yo'q,
shuning uchun u faqat havola sifatida ko'rsatiladi.
"""
import logging
import re
import time

from sqlalchemy.ext.asyncio import AsyncSession

from ..bot.core import bot
from ..config import settings
from ..db import get_settings

log = logging.getLogger("mezon.membership")

TTL = 600  # obuna bo'lgan foydalanuvchi 10 daqiqada bir qayta tekshiriladi
_ok_until: dict[int, float] = {}


def handle(v: str) -> str:
    """'@nom', 'nom' yoki to'liq havoladan faqat nomni oladi."""
    v = re.sub(r"^https?://(www\.)?(t\.me|instagram\.com)/", "", (v or "").strip())
    return v.replace("@", "").strip("/")


def links(cfg: dict[str, str]) -> dict:
    tg, ig = handle(cfg["contact_telegram"]), handle(cfg["instagram"])
    return {
        "required": cfg.get("require_follow") == "1" and bool(tg),
        "telegram": tg,
        "telegram_url": f"https://t.me/{tg}" if tg else "",
        "instagram": ig,
        "instagram_url": f"https://www.instagram.com/{ig}/" if ig else "",
    }


async def check(tg_id: int, cfg: dict[str, str], fresh: bool = False) -> bool:
    """Foydalanuvchi kanalga a'zo bo'lsa (yoki tekshiruv o'chiq bo'lsa) True."""
    info = links(cfg)
    if not info["required"] or bot is None or tg_id in settings.admin_ids:
        return True
    now = time.monotonic()
    if not fresh and _ok_until.get(tg_id, 0) > now:
        return True
    try:
        m = await bot.get_chat_member("@" + info["telegram"], tg_id)
    except Exception as e:  # bot kanalda admin emas, kanal topilmadi yoki tarmoq xatosi
        # sozlama xatosi tufayli hamma foydalanuvchi bloklanib qolmasin
        log.error("Kanal a'zoligini tekshirib bo'lmadi (bot @%s kanalida adminmi?): %s", info["telegram"], e)
        return True
    # tuple: aiogram status — str Enum, set'da hash mos kelmaydi
    ok = m.status in ("creator", "administrator", "member") or (
        m.status == "restricted" and getattr(m, "is_member", False)
    )
    if ok:
        _ok_until[tg_id] = now + TTL
    else:
        _ok_until.pop(tg_id, None)
    return ok


async def diagnose(cfg: dict[str, str]) -> dict:
    """Admin uchun: majburiy obuna haqiqatda ishlayaptimi (bot kanalda adminmi)."""
    info = links(cfg)
    if not info["required"]:
        return {"ok": True, "text": "Majburiy obuna o'chiq"}
    if bot is None:
        return {"ok": False, "text": "Bot tokeni yo'q (sinov rejimi) — tekshiruv ishlamaydi"}
    ch = "@" + info["telegram"]
    try:
        me = await bot.me()
        m = await bot.get_chat_member(ch, me.id)
    except Exception as e:
        return {"ok": False, "text": f"{ch} kanali topilmadi yoki bot unga qo'shilmagan ({e}). Obuna tekshirilmayapti!"}
    if m.status not in ("administrator", "creator"):
        return {"ok": False, "text": f"Bot {ch} kanalida admin emas. Obuna tekshirilmayapti!"}
    return {"ok": True, "text": f"Ishlayapti: bot {ch} kanalida admin"}


async def is_member(s: AsyncSession, tg_id: int, fresh: bool = False) -> bool:
    return await check(tg_id, await get_settings(s), fresh)
