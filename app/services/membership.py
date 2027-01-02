"""Majburiy obuna: Telegram kanal (bot tekshiradi) va Instagram (tugma bosilgani tekshiriladi).

Telegram kanal a'zoligini bot `getChatMember` orqali tekshiradi. Buning uchun bot kanalga
**admin** qilib qo'shilgan bo'lishi kerak. Instagram obunasini tekshiradigan ochiq API yo'q,
shuning uchun Instagram tugmasi kamida bir marta bosilgani talab qilinadi (User.ig_opened):
ilovada tugma serverga xabar beradi, botda esa havola server orqali o'tadi (/ig/<belgi>).
"""
import hashlib
import hmac
import logging
import re
import time

from sqlalchemy.ext.asyncio import AsyncSession

from ..bot.core import bot, webapp_url
from ..config import settings
from ..db import get_settings
from ..models import User

log = logging.getLogger("mezon.membership")

# Kanaldan chiqqanini Telegram botga darhol xabar qiladi (handlers.member_changed -> forget).
# Xabar yetib kelmasa ham a'zolik har daqiqada qayta so'raladi.
TTL = 60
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


def forget(tg_id: int) -> None:
    """Kanaldagi holati o'zgardi: keyingi so'rovda Telegram'dan qaytadan so'raladi."""
    _ok_until.pop(tg_id, None)


def _sign(tg_id: int) -> str:
    return hmac.new(settings.secret_key.encode(), f"ig:{tg_id}".encode(), hashlib.sha256).hexdigest()[:24]


def ig_link(tg_id: int) -> str:
    """Botdagi Instagram tugmasi: bosilganini server belgilab, Instagram'ga yo'naltiradi."""
    return webapp_url() + f"ig/{tg_id}-{_sign(tg_id)}"


def ig_token_user(token: str) -> int | None:
    tg_id, _, sig = token.partition("-")
    if tg_id.isascii() and tg_id.isdigit() and hmac.compare_digest(sig.encode(), _sign(int(tg_id)).encode()):
        return int(tg_id)
    return None


async def check(user: User, cfg: dict[str, str], fresh: bool = False) -> dict[str, bool]:
    """Obuna holati: {"ok", "telegram", "instagram"}. Tekshiruv o'chiq bo'lsa va adminga — hammasi True."""
    info = links(cfg)
    if not info["required"] or bot is None or user.tg_id in settings.admin_ids:
        return {"ok": True, "telegram": True, "instagram": True}
    telegram = await in_channel(user.tg_id, cfg, fresh)
    instagram = bool(user.ig_opened or not info["instagram"])
    return {"ok": telegram and instagram, "telegram": telegram, "instagram": instagram}


async def in_channel(tg_id: int, cfg: dict[str, str], fresh: bool = False) -> bool:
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


async def status(s: AsyncSession, user: User, fresh: bool = False) -> dict[str, bool]:
    return await check(user, await get_settings(s), fresh)
