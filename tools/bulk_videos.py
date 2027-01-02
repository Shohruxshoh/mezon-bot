"""Ko'p video yechimni birdan ulash (admin panelda bittalab yuklash o'rniga).

Shu fayl va vVV_qNN.mp4 videolar (720p, tayyor siqilgan) bitta papkada turadi, serverda masalan data/yukla/:
  docker compose exec -T app python /app/data/yukla/bulk_videos.py          # faqat tekshiradi, hech narsa o'zgarmaydi
  docker compose exec -T app python /app/data/yukla/bulk_videos.py --yoz    # ulaydi
Videosi bor savolga tegilmaydi, qayta ishga tushirish xavfsiz. hajm.json — yo'lda buzilgan faylni aniqlash uchun.
"""
import asyncio
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from sqlalchemy import select  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import Session  # noqa: E402
from app.models import Chapter, Question, Video  # noqa: E402

SRC = Path(__file__).resolve().parent


async def main(write: bool) -> int:
    want = json.loads((SRC / "hajm.json").read_text(encoding="utf-8"))
    bad = [n for n, h in want.items()
           if not (SRC / n).is_file() or hashlib.sha256((SRC / n).read_bytes()).hexdigest() != h]
    if bad:
        print("XATO: yetishmayotgan yoki buzilgan fayllar:", *bad)
        return 1
    added, has, made = 0, [], []
    try:
        async with Session() as s:
            for name in sorted(want):
                v, n = map(int, re.fullmatch(r"v(\d+)_q(\d+)\.mp4", name).groups())
                q = (await s.execute(select(Question).join(Chapter, Chapter.id == Question.chapter_id)
                                     .where(Chapter.num == v, Question.num == n))).scalar_one_or_none()
                if q is None:
                    raise RuntimeError(f"Bazada {v}-variant, {n}-savol yo'q")
                if q.video_id:
                    has.append(name)
                    continue
                added += 1
                if not write:
                    continue
                rel = f"videos/ch{v:02d}_q{n:02d}_{int(time.time())}.mp4"
                dst = settings.media_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                made.append(dst)
                shutil.copyfile(SRC / name, dst)
                row = Video(path=rel, size=dst.stat().st_size, title=f"{v}-variant, {n}-savol yechimi", optimized=True)
                s.add(row)
                await s.flush()
                q.video_id = row.id
            await s.commit()
    except BaseException:
        for p in made:
            p.unlink(missing_ok=True)
        raise
    print(f"{'Ulandi' if write else 'Ulanadi (hozircha faqat tekshiruv)'}: {added} ta; oldindan videosi bor: {len(has)} ta", *has)
    return 0


sys.exit(asyncio.run(main("--yoz" in sys.argv)))
