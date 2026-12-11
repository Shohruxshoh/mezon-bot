"""Yuklangan videoni telefon uchun tayyorlash: 720p, H.264, +faststart.

Telefonda olingan video (1080p/4K, yuqori bitreyt) sekin internetda uzoq yuklanadi, ko'pincha
"moov" bloki fayl oxirida bo'lgani uchun to'liq yuklanmaguncha boshlanmaydi ham. Bu yerda har bir
video fon rejimida qayta kodlanadi: hajmi bir necha barobar kichrayadi va darhol boshlanadi.
Qayta ishlanguncha asl video beriladi. ffmpeg bo'lmasa (masalan, kompyuterda sinash), hech narsa qilinmaydi.
"""
import asyncio
import contextlib
import logging
import os
import shutil
from pathlib import Path, PurePosixPath

from sqlalchemy import select

from ..config import settings
from ..db import Session
from ..models import Video

log = logging.getLogger("mezon.video")

MAX_SIDE = 1280  # uzun tomoni (720p)
DELETE_OLD_AFTER = 20 * 60  # eski fayl: ochiq video havolalari (15 daqiqa) tugagach o'chiriladi

_queue: asyncio.Queue[int] = asyncio.Queue()

# uzun tomoni 1280 dan oshmaydi (yotiq va tik videolar uchun), o'lchamlar juft bo'ladi (H.264 talabi)
SCALE = (
    f"scale='if(gte(iw,ih),min({MAX_SIDE},iw),-2)':'if(gte(iw,ih),-2,min({MAX_SIDE},ih))',"
    "scale=trunc(iw/2)*2:trunc(ih/2)*2"
)


def available() -> bool:
    return shutil.which(settings.ffmpeg_bin) is not None


def enqueue(video_id: int) -> None:
    if available():
        _queue.put_nowait(video_id)


async def worker() -> None:
    if not available():
        log.warning("ffmpeg topilmadi: videolar siqilmaydi")
        return
    async with Session() as s:
        for vid in (await s.execute(select(Video.id).where(Video.optimized.is_(False)))).scalars():
            _queue.put_nowait(vid)
    while True:
        vid = await _queue.get()
        try:
            await optimize(vid)
        except Exception:
            log.exception("Video #%s ni qayta ishlashda xato", vid)


async def _ffmpeg(*args) -> bool:
    cmd = [settings.ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", *map(str, args)]
    if os.name == "posix" and shutil.which("nice"):  # serverdagi boshqa loyihalarni sekinlashtirmasin
        cmd = ["nice", "-n", "15", *cmd]
    p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    _, err = await p.communicate()
    if p.returncode:
        log.error("ffmpeg xatosi: %s", err.decode(errors="replace")[-800:])
    return p.returncode == 0


async def optimize(video_id: int) -> None:
    async with Session() as s:
        v = await s.get(Video, video_id)
        if not v or v.optimized:
            return
        rel = PurePosixPath(v.path)
    src = settings.media_dir / rel
    if not src.is_file():
        return
    new_rel = rel.with_name(rel.stem + "_m.mp4")
    dst = settings.media_dir / new_rel
    tmp = dst.with_suffix(".part")
    log.info("Video #%s siqilmoqda (%d MB)", video_id, src.stat().st_size // 2**20)

    ok = await _ffmpeg(
        "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", SCALE,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-maxrate", "2M", "-bufsize", "4M",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-f", "mp4", tmp,
    )
    if ok and tmp.stat().st_size >= src.stat().st_size:
        # video allaqachon yengil: sifatni buzmasdan faqat boshlanishini tezlashtiramiz
        ok = await _ffmpeg("-i", src, "-map", "0", "-c", "copy", "-movflags", "+faststart", "-f", "mp4", tmp)

    async with Session() as s:
        v = await s.get(Video, video_id)
        if not v:
            tmp.unlink(missing_ok=True)
            return
        if not ok:  # buzuq fayl: asl holida qoladi, har ishga tushishda qayta urinilmaydi
            tmp.unlink(missing_ok=True)
            v.optimized = True
            await s.commit()
            return
        tmp.replace(dst)
        old = settings.media_dir / v.path
        v.path, v.size, v.optimized = str(new_rel), dst.stat().st_size, True
        await s.commit()
    log.info("Video #%s tayyor: %d MB", video_id, dst.stat().st_size // 2**20)
    asyncio.create_task(_delete_later(old))


async def _delete_later(path: Path) -> None:
    await asyncio.sleep(DELETE_OLD_AFTER)
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
