"""Fon vazifalari: vaqti tugagan testlar, olimpiada e'loni, eslatma, boshlanishi va natijalari."""
import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select

from ..db import Session
from ..models import Olympiad, User, utcnow
from ..utils import esc, fmt_local
from . import notify

log = logging.getLogger(__name__)
TICK = 30


def _kb(text: str, route: str):
    from .sales import webapp_button

    return webapp_button(text, route)


async def _all_tg_ids(s) -> list[int]:
    return list((await s.execute(select(User.tg_id))).scalars())


async def announce(oid: int) -> None:
    async with Session() as s:
        o = await s.get(Olympiad, oid)
        if not o or o.announced:
            return
        o.announced = True
        await s.commit()
        ids = await _all_tg_ids(s)
    text = (
        f"🏆 <b>Yangi olimpiada: {esc(o.title)}</b>\n\n"
        f"🗓 {fmt_local(o.start_at)} (Toshkent vaqti)\n"
        f"⏱ {o.duration_min} daqiqa · {len(o.question_ids)} ta savol\n"
        + (f"\n{esc(o.description)}\n" if o.description else "")
        + "\nSavollar MEZON kitobidan. Tayyorlaning va o'z vaqtida qatnashing!"
    )
    await notify.broadcast(ids, text, _kb("🏆 Olimpiada", f"olympiad/{o.id}"))


async def tick() -> None:
    from ..routers.olympiads import end_at, finalize_expired, ranking

    now = utcnow()
    async with Session() as s:
        rows = (await s.execute(select(Olympiad).where(Olympiad.results_sent.is_(False)))).scalars().all()
        for o in rows:
            end = end_at(o)
            if not o.reminded and o.start_at - timedelta(hours=1) <= now < o.start_at:
                o.reminded = True
                await s.commit()
                ids = await _all_tg_ids(s)
                asyncio.create_task(
                    notify.broadcast(
                        ids,
                        f"⏰ <b>{esc(o.title)}</b> 1 soatdan keyin boshlanadi ({fmt_local(o.start_at)}).",
                        _kb("🏆 Olimpiada", f"olympiad/{o.id}"),
                    )
                )
            elif not o.started_sent and o.start_at <= now < end:
                o.started_sent = o.reminded = True
                await s.commit()
                ids = await _all_tg_ids(s)
                asyncio.create_task(
                    notify.broadcast(
                        ids,
                        f"🚀 <b>{esc(o.title)}</b> boshlandi! {o.duration_min} daqiqa vaqtingiz bor.",
                        _kb("▶️ Qatnashish", f"olympiad/{o.id}"),
                    )
                )
            elif now >= end:
                o.results_sent = o.started_sent = o.reminded = True
                await finalize_expired(s, o)
                rows_rank = await ranking(s, o)
                tg = dict((await s.execute(select(User.id, User.tg_id))).all())
                asyncio.create_task(_send_results(o, rows_rank, tg))


async def _send_results(o: Olympiad, rows: list[dict], tg: dict) -> None:
    total = len(rows)
    for i, r in enumerate(rows):
        await notify.to_user(
            tg[r["user_id"]],
            f"🏁 <b>{esc(o.title)}</b> yakunlandi!\n\n"
            f"Natijangiz: <b>{r['score']}/{r['total']}</b>\nO'rningiz: <b>{r['rank']}</b> / {total}\n\n"
            "Xatolaringiz ustida ishlash uchun video yechimlarni ko'ring.",
            _kb("📊 Natijalar", f"olympiad/{o.id}"),
        )
        if (i + 1) % 20 == 0:
            await asyncio.sleep(1.05)


async def loop() -> None:
    from ..routers.tests import finalize_expired_tests

    while True:
        try:
            async with Session() as s:
                await finalize_expired_tests(s)
            await tick()
            async with Session() as s:
                pending = (
                    await s.execute(select(Olympiad.id).where(Olympiad.announced.is_(False), Olympiad.start_at > utcnow()))
                ).scalars().all()
            for oid in pending:
                await announce(oid)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Fon vazifasida xato")
        await asyncio.sleep(TICK)
