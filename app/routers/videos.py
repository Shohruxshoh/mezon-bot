from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import is_admin, registered_user
from ..config import settings
from ..db import get_session
from ..models import Attempt, Chapter, Olympiad, Question, User, Video, utcnow
from ..services.access import sign_video, try_watch, verify_video_token, video_status

router = APIRouter()


@router.get("/api/videos")
async def library(user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    """Video yechimi bor savollar, boblar bo'yicha."""
    q = (
        select(Question, Chapter)
        .join(Chapter, Chapter.id == Question.chapter_id)
        .where(Question.video_id.isnot(None))
        .order_by(Chapter.num, Question.num)
    )
    if not is_admin(user):
        q = q.where(Chapter.published.is_(True))
    rows = (await s.execute(q)).all()
    out: dict[int, dict] = {}
    for q, c in rows:
        ch = out.setdefault(c.num, {"chapter": c.num, "title": c.title, "items": []})
        ch["items"].append({"question_id": q.id, "num": q.num, "video_id": q.video_id, "image": f"/media/{q.image}"})
    return {"status": await video_status(s, user), "chapters": list(out.values())}


async def _olympiad_locked(s: AsyncSession, video_id: int) -> bool:
    """Davom etayotgan olimpiada savolining videosi olimpiada tugaguncha yopiq."""
    q_ids = list((await s.execute(select(Question.id).where(Question.video_id == video_id))).scalars())
    if not q_ids:
        return False
    now = utcnow()
    for o in (await s.execute(select(Olympiad).where(Olympiad.start_at <= now))).scalars():
        if now < o.start_at + timedelta(minutes=o.duration_min) and set(q_ids) & set(o.question_ids):
            return True
    return False


async def _allowed(s: AsyncSession, user: User, video_id: int) -> bool:
    """Video ochiq bobdagi savolniki bo'lsa, yoki foydalanuvchi shu savol tushgan olimpiadada qatnashgan bo'lsa."""
    if is_admin(user):
        return True
    rows = (
        await s.execute(
            select(Question.id, Chapter.published)
            .join(Chapter, Chapter.id == Question.chapter_id)
            .where(Question.video_id == video_id)
        )
    ).all()
    if any(pub for _, pub in rows):
        return True
    q_ids = {qid for qid, _ in rows}
    attempts = (
        await s.execute(
            select(Attempt.question_ids).where(
                Attempt.user_id == user.id, Attempt.olympiad_id.isnot(None), Attempt.finished_at.isnot(None)
            )
        )
    ).scalars()
    return any(q_ids & set(ids or []) for ids in attempts)


@router.post("/api/videos/{video_id}/play")
async def play(video_id: int, user: User = Depends(registered_user), s: AsyncSession = Depends(get_session)):
    v = await s.get(Video, video_id)
    if not v:
        raise HTTPException(404, "Video topilmadi")
    if not await _allowed(s, user, video_id):
        raise HTTPException(403, "Bu video hozircha yopiq")
    if await _olympiad_locked(s, video_id):
        raise HTTPException(423, "Bu savol hozir olimpiadada. Video olimpiada tugagach ochiladi.")
    ok, status = await try_watch(s, user, video_id)
    if not ok:
        return JSONResponse(
            {"detail": "Bu oy uchun bepul videolar tugadi", "need_subscription": True, "status": status}, 402
        )
    return {"url": f"/media/v/{sign_video(video_id, user.id)}", "title": v.title, "status": status}


@router.get("/media/v/{token}")
async def stream(token: str, s: AsyncSession = Depends(get_session)):
    vid = verify_video_token(token)
    v = await s.get(Video, vid) if vid else None
    if not v:
        raise HTTPException(403, "Havola eskirgan. Videoni qaytadan oching.")
    path = (settings.media_dir / v.path).resolve()
    if not path.is_file() or settings.media_dir.resolve() not in path.parents:
        raise HTTPException(404, "Fayl topilmadi")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, max-age=600"})

