import html
import re
from datetime import datetime, timedelta

from .config import settings


def normalize_phone(raw: str) -> str | None:
    """'+998 91 082-48-82', '910824882' -> '+998910824882'. Noto'g'ri bo'lsa None."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    return None


def pretty_phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 12:
        return f"+{d[:3]} {d[3:5]} {d[5:8]} {d[8:10]} {d[10:]}"
    return p or ""


def money(v: int | str) -> str:
    return f"{int(v):,}".replace(",", " ") + " so'm"


def esc(s) -> str:
    return html.escape(str(s or ""))


def clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").strip())
    return s[:64]


def to_local(dt: datetime) -> datetime:
    return dt + timedelta(hours=settings.tz_offset_hours)


def from_local(dt: datetime) -> datetime:
    return dt - timedelta(hours=settings.tz_offset_hours)


def fmt_local(dt: datetime) -> str:
    return to_local(dt).strftime("%d.%m.%Y %H:%M")
