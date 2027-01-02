import asyncio
import contextlib
import logging
import re
from contextlib import asynccontextmanager
from html import escape

from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import update

from .bot.core import bot, dp, info, webapp_url
from .bot.handlers import router as bot_router
from .config import ROOT, settings
from .db import Session, get_settings, init_db
from .models import User
from .routers import admin, olympiads, sales, tests, users, videos
from .services import jobs, membership, video_opt
from .services.membership import handle

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("mezon")

WEB = ROOT / "webapp"


async def setup_bot() -> None:
    me = await bot.get_me()
    info["username"] = me.username
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Boshlash"),
            BotCommand(command="buyurtma", description="Kitob buyurtma qilish"),
        ]
    )
    if webapp_url().startswith("https://"):
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="MEZON", web_app=WebAppInfo(url=webapp_url())))
    log.info("Bot: @%s", me.username)
    async with Session() as s:
        st = await membership.diagnose(await get_settings(s))
    if not st["ok"]:
        log.error("Majburiy obuna: %s", st["text"])
        for uid in settings.admin_ids:
            with contextlib.suppress(Exception):
                await bot.send_message(uid, "⚠️ <b>Majburiy obuna ishlamayapti</b>\n\n" + st["text"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.bot_token and settings.secret_key == "change-me":
        raise RuntimeError("SECRET_KEY ni .env faylida o'zgartiring (uzun tasodifiy satr)")
    await init_db()
    tasks = []
    if bot and settings.run_bot:
        dp.include_router(bot_router)
        await setup_bot()
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False)))
    tasks.append(asyncio.create_task(jobs.loop()))
    tasks.append(asyncio.create_task(video_opt.worker()))
    yield
    for t in tasks:
        t.cancel()
    for t in tasks:
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await t
    if bot:
        await bot.session.close()


app = FastAPI(title="MEZON", lifespan=lifespan, docs_url=None, redoc_url=None)
for r in (users.router, tests.router, videos.router, olympiads.router, sales.router, admin.router):
    app.include_router(r)

(settings.media_dir / "questions").mkdir(parents=True, exist_ok=True)
(settings.media_dir / "promo").mkdir(parents=True, exist_ok=True)
app.mount("/media/promo", StaticFiles(directory=settings.media_dir / "promo"), name="promo")
app.mount("/media/questions", StaticFiles(directory=settings.media_dir / "questions"), name="questions")
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def revalidate_static(request, call_next):
    # yangilangan JS/CSS Telegram ichida darhol ko'rinsin (o'zgarmagan bo'lsa 304 qaytadi)
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
async def index():
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/privacy")
async def privacy():
    """Maxfiylik siyosati (BotFather → Bot Settings → Privacy Policy). Aloqa ma'lumotlari sozlamalardan olinadi."""
    async with Session() as s:
        cfg = await get_settings(s)
    phone = cfg["contact_phone"]
    html = (WEB / "privacy.html").read_text(encoding="utf-8")
    for k, v in {
        "PHONE_TEL": re.sub(r"[^\d+]", "", phone),
        "PHONE": phone,
        "CHANNEL": handle(cfg["contact_telegram"]),
        "INSTAGRAM": handle(cfg["instagram"]),
    }.items():
        html = html.replace("{{" + k + "}}", escape(v))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/ig/{token}")
async def open_instagram(token: str):
    """Botdagi Instagram tugmasi: kim bosganini belgilab, sahifaga yo'naltiradi."""
    tg_id = membership.ig_token_user(token)
    async with Session() as s:
        if tg_id is not None:
            await s.execute(update(User).where(User.tg_id == tg_id).values(ig_opened=True))
            await s.commit()
        url = membership.links(await get_settings(s))["instagram_url"]
    return RedirectResponse(url or "/", 302, headers={"Cache-Control": "no-store"})


@app.get("/health")
async def health():
    return {"ok": True}
