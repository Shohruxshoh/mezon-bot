import hashlib
import hmac
import json
import os
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

_tmp = tempfile.mkdtemp()
os.environ.update(
    DATABASE_URL=f"sqlite+aiosqlite:///{_tmp}/t.db".replace("\\", "/"),
    MEDIA_DIR=_tmp,
    DEV_MODE="1",
    RUN_BOT="0",
    BOT_TOKEN="",
    ADMIN_IDS="1",
    SECRET_KEY="test",
)
os.makedirs(f"{_tmp}/questions", exist_ok=True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import validate_init_data  # noqa: E402
from app.main import app  # noqa: E402

ADMIN = {"X-Dev-User": "1"}


VARIANTS = json.loads((Path(__file__).parents[1] / "seed" / "variants.json").read_text(encoding="utf-8"))
KEY1 = "".join(q["answer"] for q in VARIANTS[0]["questions"])  # 1-variant javoblari


def H(uid):
    return {"X-Dev-User": str(uid)}


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        for uid in (1, 2, 3, 4):
            r = client.post(
                "/api/me/register",
                headers=H(uid),
                json={"first_name": f"Ism{uid}", "last_name": "Familiya", "phone": f"90 000 00 0{uid}", "region": "Toshkent shahri"},
            )
            assert r.status_code == 200
        yield client


def sign(data: dict, token: str) -> str:
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode({**data, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


def test_init_data_signature():
    token = "123:ABC"
    data = {"auth_date": str(int(time.time())), "user": json.dumps({"id": 42, "first_name": "A"}), "query_id": "x"}
    assert validate_init_data(sign(data, token), token)["id"] == 42
    with pytest.raises(ValueError):
        validate_init_data(sign(data, token), "999:WRONG")
    old = {**data, "auth_date": str(int(time.time()) - 30 * 86400)}
    with pytest.raises(ValueError):
        validate_init_data(sign(old, token), token)


def test_requires_auth_and_registration(c):
    assert c.get("/api/me").status_code == 401
    assert c.get("/api/chapters", headers=H(99)).status_code == 403  # ro'yxatdan o'tmagan
    r = c.post("/api/me/register", headers=H(99), json={"first_name": "Ab", "last_name": "Cd", "phone": "123", "region": "Toshkent shahri"})
    assert r.status_code == 422


def test_seeded_questions(c):
    ch = c.get("/api/chapters", headers=ADMIN).json()  # admin yopiq boblarni ham ko'radi
    assert len(ch) == 150 and sum(x["questions"] for x in ch) == 1500


def test_variants(c):
    from app.config import ROOT

    seed = json.loads((ROOT / "seed" / "variants.json").read_text(encoding="utf-8"))
    ch = c.get("/api/chapters", headers=ADMIN).json()
    assert [x["num"] for x in ch] == [*range(1, 151)]
    assert all(x["questions"] == 10 and not x["published"] for x in ch)
    assert all((ROOT / "media" / q["image"]).is_file() for v in seed for q in v["questions"])
    key = "".join(q["answer"] for q in seed[2]["questions"])
    assert _solve(c, 1, 3, key)["score"] == 10


def test_variants_keep_old_data(tmp_path):
    """Ishlab turgan baza: eski bob testlari, natijalar va savollar o'chmaydi, faqat arxivlanadi; ikkinchi marta yuklanmaydi."""
    import asyncio

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.db import seed
    from app.models import Attempt, Base, Chapter, Question, User

    async def run():
        eng = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'old.db').as_posix()}")
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = async_sessionmaker(eng, expire_on_commit=False)
        async with S() as s:
            for n in range(1, 26):
                s.add(Chapter(num=n, title=f"Bob {n}", page=n, published=n == 1, questions=[Question(num=1, image="x", answer="a")]))
            s.add(User(tg_id=1))
            await s.flush()
            s.add(Attempt(user_id=1, chapter_id=1, question_ids=[1], answers={"1": "a"}, score=1, total=1))
            await s.commit()
        for _ in range(2):
            async with S() as s:
                await seed(s)
        async with S() as s:
            old = await s.get(Chapter, (await s.get(Attempt, 1)).chapter_id)
            assert (old.num, old.title, old.published) == (1001, "Bob 1", False)
            assert (await s.execute(select(func.count()).select_from(Chapter))).scalar_one() == 175
        await eng.dispose()

    asyncio.run(run())


def test_new_variants_added_to_running_db(tmp_path):
    """Serverdagi holat: 30 variant ishlayapti, arxiv 101–125 raqamda. Yangilanishda arxiv 1001–1025 ga o'tadi,
    31–150 qo'shiladi, mavjud variantlarning ochiqligi, videosi va natijalari o'zgarmaydi."""
    import asyncio

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.db import seed
    from app.models import Attempt, Base, Chapter, Question, Setting, User, Video

    async def run():
        eng = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'live.db').as_posix()}")
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = async_sessionmaker(eng, expire_on_commit=False)
        async with S() as s:
            s.add(Video(id=1, path="v.mp4", size=1))
            for n in [*range(101, 126), *range(1, 31)]:
                q = Question(num=1, image=f"{n}", answer="a", video_id=1 if n <= 30 else None)
                s.add(Chapter(num=n, title=f"T{n}", page=0, published=n <= 30, questions=[q]))
            s.add(Setting(key="variants_loaded", value="1"))
            s.add(User(tg_id=1))
            await s.flush()
            ids = {c.num: c.id for c in (await s.execute(select(Chapter))).scalars()}
            s.add(Attempt(user_id=1, chapter_id=ids[1], question_ids=[1], answers={"1": "a"}, score=1, total=1))
            await s.commit()
        for _ in range(2):
            async with S() as s:
                await seed(s)
        async with S() as s:
            ch = {c.num: c for c in (await s.execute(select(Chapter))).scalars()}
            assert sorted(ch) == [*range(1, 151), *range(1001, 1026)]
            assert all(ch[n].id == ids[n] and ch[n].published and ch[n].title == f"T{n}" for n in range(1, 31))
            assert all(ch[n + 900].id == ids[n] and not ch[n + 900].published for n in range(101, 126))
            assert all(not ch[n].published and ch[n].title.startswith("Aralash test (") for n in range(31, 151))
            qs = (await s.execute(select(Question))).scalars().all()
            assert sum(q.video_id == 1 for q in qs) == 30 and len(qs) == 55 + 1200
        await eng.dispose()

    asyncio.run(run())


def test_only_published_chapters_visible(c):
    assert c.get("/api/chapters", headers=H(2)).json() == []  # boshida hammasi yopiq
    assert c.get("/api/chapters/1/test", headers=H(2)).status_code == 404
    assert c.get("/api/chapters/1/test", headers=ADMIN).status_code == 200  # admin ko'rib chiqa oladi
    assert c.patch("/api/admin/chapters/1", headers=H(2), json={"published": True}).status_code == 403
    assert c.patch("/api/admin/chapters/1", headers=ADMIN, json={"published": True}).status_code == 200
    ch = c.get("/api/chapters", headers=H(2)).json()
    assert [x["num"] for x in ch] == [1]
    assert c.get("/api/chapters/1/test", headers=H(2)).status_code == 200
    assert c.post("/api/chapters/2/start", headers=H(2)).status_code == 404


def _start(c, uid, num):
    r = c.post(f"/api/chapters/{num}/start", headers=H(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _answer(c, uid, t, i, ans):
    return c.post(
        f"/api/attempts/{t['attempt_id']}/answer", headers=H(uid), json={"question_id": t["questions"][i]["id"], "answer": ans}
    )


def _solve(c, uid, num, key="a" * 10):
    t = _start(c, uid, num)
    for i, k in enumerate(key):
        r = _answer(c, uid, t, i, k)
        assert r.status_code == 200
    assert r.json()["finished"] is True
    return r.json()["result"]


def _key(num, wrong=0):
    key = [q["answer"] for q in VARIANTS[num - 1]["questions"]]
    return "".join(("a" if k != "a" else "b") if i < wrong else k for i, k in enumerate(key))


def _clock(monkeypatch):
    """Test routeridagi soatni oldinga surish uchun."""
    from app.models import utcnow
    from app.routers import tests as tests_mod

    shift = {"s": 0}
    monkeypatch.setattr(tests_mod, "utcnow", lambda: utcnow() + timedelta(seconds=shift["s"]))
    return shift


def test_scoring_hides_and_reveals_answers(c):
    assert "image" not in c.get("/api/chapters/1/test", headers=H(2)).text  # savollar boshlashdan oldin berilmaydi
    assert KEY1[0] == "b"  # birinchisiga ataylab xato javob beramiz
    t = _start(c, 2, 1)
    assert "answer" not in t["questions"][0]
    for i, k in enumerate("a" + KEY1[1:9]):
        assert "result" not in _answer(c, 2, t, i, k).json()
    assert c.get(f"/api/attempts/{t['attempt_id']}", headers=H(2)).status_code == 404  # tugamagan natija berilmaydi
    r = _answer(c, 2, t, 9, KEY1[9]).json()["result"]
    assert r["score"] == 9 and r["total"] == 10
    assert r["items"][0]["ok"] is False and r["items"][0]["correct"] == "b"
    assert c.get(f"/api/attempts/{r['id']}", headers=H(3)).status_code == 404  # boshqaning natijasi yopiq


def test_no_skip_no_change_no_exit(c):
    t = _start(c, 3, 1)
    assert _answer(c, 3, t, 1, "a").status_code == 409  # savol tashlab ketilmaydi
    assert _answer(c, 3, t, 0, "x").status_code == 422
    assert _answer(c, 2, t, 0, "a").status_code == 404  # birovning testi
    assert _answer(c, 3, t, 0, "a").status_code == 200
    first = str(t["questions"][0]["id"])
    assert _answer(c, 3, t, 0, "b").json()["answers"] == {first: "a"}  # berilgan javob o'zgarmaydi
    assert c.post(f"/api/attempts/{t['attempt_id']}/timeout", headers=H(3)).status_code == 409  # vaqtidan oldin yakunlab bo'lmaydi
    # ilova qayta ochilsa: o'sha urinish, o'sha vaqt
    assert c.get("/api/me", headers=H(3)).json()["active_test"] == 1
    assert c.get("/api/chapters/2/test", headers=H(3)).json() == {"active_chapter": 1}
    again = _start(c, 3, 1)
    assert (again["attempt_id"], again["end_at"], again["answers"]) == (t["attempt_id"], t["end_at"], {first: "a"})
    c.patch("/api/admin/chapters/2", headers=ADMIN, json={"published": True})
    assert c.post("/api/chapters/2/start", headers=H(3)).status_code == 409  # boshqa testni boshlab bo'lmaydi
    c.patch("/api/admin/chapters/2", headers=ADMIN, json={"published": False})
    for i in range(1, 10):
        r = _answer(c, 3, t, i, "a")
    assert r.json()["finished"] is True
    assert c.get("/api/me", headers=H(3)).json()["active_test"] is None


def test_time_limit(c, monkeypatch):
    from datetime import datetime

    clock = _clock(monkeypatch)
    t = _start(c, 4, 1)
    left = datetime.fromisoformat(t["end_at"][:-1]) - datetime.fromisoformat(t["server_now"][:-1])
    assert timedelta(minutes=29, seconds=58) < left <= timedelta(minutes=30)
    _answer(c, 4, t, 0, "b")
    clock["s"] = 30 * 60 + 1
    r = c.post(f"/api/attempts/{t['attempt_id']}/timeout", headers=H(4)).json()["result"]
    assert (r["score"], r["total"], r["duration_sec"]) == (1, 10, 1800)

    # ilova yopilib ketgan: kechikkan javob qabul qilinmaydi
    t = _start(c, 4, 1)
    clock["s"] += 3600
    r = _answer(c, 4, t, 0, "b").json()
    assert r["finished"] and r["result"]["score"] == 0 and r["result"]["duration_sec"] == 1800

    # umuman qaytmagan foydalanuvchining testini fon vazifasi yakunlaydi
    import asyncio

    from app.db import Session
    from app.routers.tests import finalize_expired_tests

    t = _start(c, 4, 1)
    clock["s"] += 3600

    async def run():
        async with Session() as s:
            await finalize_expired_tests(s)

    asyncio.run(run())
    assert c.get(f"/api/attempts/{t['attempt_id']}", headers=H(4)).json()["duration_sec"] == 1800


def _upload_video(c, qid):
    r = c.post(f"/api/admin/questions/{qid}/video", headers=ADMIN, files={"file": ("v.mp4", b"\x00" * 2048, "video/mp4")})
    assert r.status_code == 200
    return r.json()["video"]["id"]


def test_videos_free_when_subscriptions_off(c):
    # 2-bob (savollar 11–20) yopiq: video foydalanuvchiga berilmaydi
    vids = [_upload_video(c, q) for q in (11, 12, 13, 14, 15)]
    assert c.post(f"/api/videos/{vids[0]}/play", headers=H(4)).status_code == 403
    assert c.get("/api/videos", headers=H(4)).json()["chapters"] == []
    c.patch("/api/admin/chapters/2", headers=ADMIN, json={"published": True})
    # bob ochiq, lekin testi yechilmagan: videolar yopiq, havolalar berilmaydi
    r = c.post(f"/api/videos/{vids[0]}/play", headers=H(4))
    assert r.status_code == 403 and "2-variantni" in r.json()["detail"]
    lib = c.get("/api/videos", headers=H(4)).json()["chapters"]
    assert lib[0]["unlocked"] is False and lib[0]["count"] == 5 and lib[0]["items"] == []
    assert c.post("/api/chapters/2/start", headers=H(4)).status_code == 403  # 1-variantdan 70% yo'q
    _solve(c, 4, 1, KEY1)
    _solve(c, 4, 2)
    lib = c.get("/api/videos", headers=H(4)).json()["chapters"]
    assert lib[0]["unlocked"] is True and len(lib[0]["items"]) == 5
    assert c.post(f"/api/videos/{vids[0]}/play", headers=H(3)).status_code == 403  # boshqa foydalanuvchiga hali yopiq
    for v in vids:  # obuna o'chiq: limit yo'q
        r = c.post(f"/api/videos/{v}/play", headers=H(4))
        assert r.status_code == 200 and r.json()["status"]["paid"] is False
    me = c.get("/api/me", headers=H(4)).json()
    assert me["config"]["subscriptions"] is False and me["config"]["plans"] == []
    assert c.get("/api/payments", headers=H(4)).status_code == 404
    assert c.post("/api/payments", headers=H(4), json={"plan": "1m"}).status_code == 404
    assert c.get("/api/admin/payments", headers=ADMIN).status_code == 404


def test_free_limit_and_subscription(c, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "subscriptions", True)
    c.patch("/api/admin/chapters/21", headers=ADMIN, json={"published": True})
    vids = [_upload_video(c, q) for q in (201, 202, 203, 204)]
    _solve(c, 3, 1, KEY1)
    _solve(c, 3, 2, _key(2))
    _solve(c, 3, 21)
    for v in vids[:3]:
        assert c.post(f"/api/videos/{v}/play", headers=H(3)).status_code == 200
    # shu videoni qayta ko'rish limitni kamaytirmaydi
    assert c.post(f"/api/videos/{vids[0]}/play", headers=H(3)).status_code == 200
    r = c.post(f"/api/videos/{vids[3]}/play", headers=H(3))
    assert r.status_code == 402 and r.json()["need_subscription"]

    # to'lov -> admin tasdiqlaydi -> obuna
    p = c.post("/api/payments", headers=H(3), json={"plan": "1m"}).json()
    assert p["amount"] == 29000
    assert c.post(f"/api/admin/payments/{p['id']}/decide", headers=H(2), json={"approve": True}).status_code == 403
    assert c.post(f"/api/admin/payments/{p['id']}/decide", headers=ADMIN, json={"approve": True}).status_code == 200
    assert c.post(f"/api/admin/payments/{p['id']}/decide", headers=ADMIN, json={"approve": True}).status_code == 409
    r = c.post(f"/api/videos/{vids[3]}/play", headers=H(3))
    assert r.status_code == 200 and r.json()["status"]["subscribed"]

    # imzolangan havola ishlaydi, soxtasi yo'q
    assert c.get(r.json()["url"]).status_code == 200
    assert c.get(r.json()["url"][:-3] + "abc").status_code == 403


def test_order_validation(c):
    bad = {"first_name": "Ali", "last_name": "Vali", "phone": "12", "region": "Toshkent shahri"}
    assert c.post("/api/orders", headers=H(2), json=bad).status_code == 422
    ok = bad | {"phone": "+998 91 082 48 82", "quantity": 3}
    r = c.post("/api/orders", headers=H(2), json=ok)
    assert r.status_code == 200 and r.json()["quantity"] == 3
    assert any(o["id"] == r.json()["id"] for o in c.get("/api/admin/orders", headers=ADMIN).json())


def test_olympiad_flow(c):
    from app.utils import to_local
    from app.models import utcnow

    start = to_local(utcnow()).strftime("%Y-%m-%dT%H:%M")
    o = c.post(
        "/api/admin/olympiads",
        headers=ADMIN,
        json={"title": "Sinov", "start_local": start, "duration_min": 10, "chapters": [5], "count": 5, "announce": False},
    ).json()
    oid = o["id"]
    assert o["questions"] == 5
    assert c.get(f"/api/olympiads/{oid}/leaderboard", headers=H(2)).status_code == 403  # hali tugamagan

    paper = c.post(f"/api/olympiads/{oid}/start", headers=H(2)).json()["paper"]
    ans = {str(q["id"]): "a" for q in paper["questions"]}
    assert c.post(f"/api/olympiads/{oid}/save", headers=H(2), json={"answers": ans}).status_code == 200
    assert c.post(f"/api/olympiads/{oid}/submit", headers=H(2), json={"answers": ans}).status_code == 200
    # ikkinchi marta qatnashib bo'lmaydi
    assert c.post(f"/api/olympiads/{oid}/start", headers=H(2)).status_code == 409
    assert c.post(f"/api/olympiads/{oid}/submit", headers=H(2), json={"answers": ans}).status_code == 409

    # 4-foydalanuvchi boshlaydi, lekin topshirmaydi
    c.post(f"/api/olympiads/{oid}/start", headers=H(4))
    c.post(f"/api/olympiads/{oid}/save", headers=H(4), json={"answers": ans})

    # vaqtni o'tkazamiz: olimpiada tugadi
    import asyncio

    from app.db import Session
    from app.models import Olympiad

    async def shift():
        async with Session() as s:
            ol = await s.get(Olympiad, oid)
            ol.start_at = ol.start_at - timedelta(minutes=30)
            await s.commit()

    asyncio.run(shift())
    assert c.post(f"/api/olympiads/{oid}/submit", headers=H(4), json={"answers": ans}).status_code == 409
    lb = c.get(f"/api/olympiads/{oid}/leaderboard", headers=H(2)).json()
    assert lb["total"] == 2  # topshirmagan ham saqlangan javoblari bilan hisoblandi
    assert lb["top"][0]["score"] == lb["top"][1]["score"]
    assert lb["me"]["user_id"]

    # 5-bob yopiq, lekin qatnashchi olimpiada savolining videosini ko'ra oladi, qatnashmagan ko'rolmaydi
    v = _upload_video(c, paper["questions"][0]["id"])
    assert c.post(f"/api/videos/{v}/play", headers=H(2)).status_code == 200
    assert c.post(f"/api/videos/{v}/play", headers=H(3)).status_code == 403


def test_follow_gate(c, monkeypatch):
    from types import SimpleNamespace

    from app.services import membership

    # bot yo'q (lokal sinov) — tekshiruv o'tkazib yuboriladi
    assert c.get("/api/me", headers=H(2)).json()["follow"]["ok"] is True

    status = {"v": "left"}

    class FakeBot:
        async def get_chat_member(self, chat_id, user_id):
            if status["v"] == "error":
                raise RuntimeError("bot kanalda admin emas")
            return SimpleNamespace(status=status["v"], is_member=False)

    monkeypatch.setattr(membership, "bot", FakeBot())
    membership._ok_until.clear()

    me = c.get("/api/me", headers=H(2)).json()
    assert me["follow"]["ok"] is False and me["follow"]["telegram_url"].startswith("https://t.me/")
    assert c.get("/api/chapters", headers=H(2)).status_code == 403
    assert c.post("/api/me/follow-check", headers=H(2)).json()["ok"] is False
    assert c.get("/api/chapters", headers=ADMIN).status_code == 200  # admin tekshirilmaydi

    # kanalga a'zo, lekin Instagram tugmasi hali bosilmagan
    status["v"] = "member"
    assert c.post("/api/me/follow-check", headers=H(2)).json() == {"ok": False, "telegram": True, "instagram": False}
    assert c.get("/api/chapters", headers=H(2)).status_code == 403
    assert c.post("/api/me/instagram", headers=H(2)).status_code == 200
    assert c.post("/api/me/follow-check", headers=H(2)).json()["ok"] is True
    assert c.get("/api/chapters", headers=H(2)).status_code == 200

    # kanaldan chiqsa: Telegram botga xabar qiladi va darhol bloklanadi
    import asyncio

    from app.bot.handlers import member_changed, router

    assert "chat_member" in router.resolve_used_update_types()
    status["v"] = "left"
    asyncio.run(member_changed(SimpleNamespace(new_chat_member=SimpleNamespace(user=SimpleNamespace(id=2)))))
    assert c.get("/api/chapters", headers=H(2)).status_code == 403

    # xabar kelmasa ham: ilova qayta ochilganda darhol, ochiq turganda ko'pi bilan bir daqiqada
    membership._ok_until[2] = float("inf")
    assert c.get("/api/me", headers=H(2)).json()["follow"]["ok"] is False
    assert c.get("/api/chapters", headers=H(2)).status_code == 403
    assert membership.TTL <= 60

    # bot kanalda admin bo'lmasa — hamma bloklanib qolmaydi
    status["v"] = "error"
    assert c.get("/api/chapters", headers=H(2)).status_code == 200

    # admin o'chirib qo'ysa — tekshiruv yo'q
    status["v"] = "left"
    assert c.put("/api/admin/settings", headers=ADMIN, json={"require_follow": "0"}).status_code == 200
    assert c.get("/api/chapters", headers=H(2)).status_code == 200
    assert c.put("/api/admin/settings", headers=ADMIN, json={"require_follow": "x"}).status_code == 422
    c.put("/api/admin/settings", headers=ADMIN, json={"require_follow": "1"})
    membership._ok_until.clear()


def test_follow_bot_instagram(c, monkeypatch):
    """Botdagi "Tekshirish": Instagram tugmasi bosilmaguncha o'tkazmaydi, havola bosilganini server belgilaydi."""
    import asyncio
    from types import SimpleNamespace

    from app.bot import handlers
    from app.services import membership

    class FakeBot:
        sent = []

        async def get_chat_member(self, chat_id, user_id):
            return SimpleNamespace(status="member")

        async def send_message(self, *a, **k):
            self.sent.append((a, k))

    bot = FakeBot()
    monkeypatch.setattr(membership, "bot", bot)
    tg = SimpleNamespace(id=900, username="yangi", full_name="Yangi", first_name="Yangi")
    answers = []

    async def answer(text, show_alert=False):
        answers.append((text, show_alert))

    def press():
        asyncio.run(handlers.follow_check(SimpleNamespace(from_user=tg, message=None, bot=bot, answer=answer)))

    press()
    assert "Instagram" in answers[-1][0] and answers[-1][1] and not bot.sent

    kb = handlers.follow_kb({"telegram_url": "https://t.me/x", "instagram_url": "https://www.instagram.com/x/"}, 900)
    path = "/ig/" + kb.inline_keyboard[1][0].url.rsplit("/ig/", 1)[1]
    r = c.get(path[:-1] + ("0" if path[-1] != "0" else "1"), follow_redirects=False)  # soxta belgi hisobga olinmaydi
    assert r.status_code == 302
    press()
    assert not bot.sent
    r = c.get(path, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "https://www.instagram.com/mezon_kitoblari/"
    press()
    assert "Rahmat" in answers[-1][0] and bot.sent
    membership._ok_until.clear()


def test_ig_column_added_to_old_db(tmp_path):
    """Serverdagi bazaga ustun qo'shiladi, foydalanuvchilar saqlanadi."""
    from sqlalchemy import create_engine, text

    from app.db import _add_missing_columns
    from app.models import Base

    with create_engine(f"sqlite:///{(tmp_path / 'u.db').as_posix()}").begin() as conn:
        Base.metadata.create_all(conn)
        conn.execute(text("ALTER TABLE users DROP COLUMN ig_opened"))
        conn.execute(text("INSERT INTO users (tg_id, bot_started, created_at) VALUES (5, 1, '2026-01-01')"))
        _add_missing_columns(conn)
        assert conn.execute(text("SELECT tg_id, ig_opened FROM users")).all() == [(5, 0)]


def test_follow_status(c, monkeypatch):
    from types import SimpleNamespace

    from app.services import membership

    assert c.get("/api/admin/follow-status", headers=ADMIN).json()["ok"] is False  # bot yo'q
    assert c.get("/api/admin/follow-status", headers=H(2)).status_code == 403

    role = {"v": "member"}

    class FakeBot:
        async def me(self):
            return SimpleNamespace(id=777)

        async def get_chat_member(self, chat_id, user_id):
            if role["v"] == "error":
                raise RuntimeError("chat not found")
            return SimpleNamespace(status=role["v"])

    monkeypatch.setattr(membership, "bot", FakeBot())
    r = c.get("/api/admin/follow-status", headers=ADMIN).json()
    assert r["ok"] is False and "admin emas" in r["text"]
    role["v"] = "error"
    assert "topilmadi" in c.get("/api/admin/follow-status", headers=ADMIN).json()["text"]
    role["v"] = "administrator"
    assert c.get("/api/admin/follow-status", headers=ADMIN).json()["ok"] is True


def test_rating(c, monkeypatch):
    clock = _clock(monkeypatch)
    region = "Xorazm viloyati"
    for uid in (5, 6, 7):
        c.post(
            "/api/me/register",
            headers=H(uid),
            json={"first_name": f"Ism{uid}", "last_name": "Fam", "phone": f"90 000 00 1{uid}", "region": region},
        )
    key = KEY1

    def solve(uid, seconds, wrong=0):
        t = _start(c, uid, 1)
        clock["s"] += seconds
        for i, k in enumerate(key):
            r = _answer(c, uid, t, i, ("a" if k != "a" else "b") if i < wrong else k)
        return r.json()["result"]

    assert abs(solve(5, 300)["duration_sec"] - 300) <= 1  # vaqt serverda o'lchanadi
    solve(6, 200)
    solve(7, 50, wrong=1)
    solve(5, 10)  # qayta yechish reytingni o'zgartirmaydi: birinchi urinish hisoblanadi
    solve(6, 10, wrong=10)
    solve(1, 5)  # admin reytingda ko'rinmaydi

    r = c.get("/api/rating", headers=H(5), params={"region": region}).json()
    top = [(x["name"], x["rank"], x["score"], round(x["duration_sec"], -1)) for x in r["top"]]
    assert top == [("Ism6 F.", 1, 10, 200), ("Ism5 F.", 2, 10, 300), ("Ism7 F.", 3, 9, 50)]
    assert r["me"]["rank"] == 2 and r["total"] == 3
    assert all(x["name"] != "Ism1 F." for x in c.get("/api/rating", headers=H(5)).json()["top"])


def test_variants_in_order(c):
    """Keyingi variant oldingisida kamida 70% to'plangandan keyin ochiladi."""
    c.post(
        "/api/me/register",
        headers=H(8),
        json={"first_name": "Ism8", "last_name": "Fam", "phone": "90 000 00 08", "region": "Navoiy viloyati"},
    )
    for n in (2, 3, 6):
        c.patch(f"/api/admin/chapters/{n}", headers=ADMIN, json={"published": True})

    def locks():
        return {x["num"]: x["locked"] and x["locked"]["num"] for x in c.get("/api/chapters", headers=H(8)).json()}

    def refused(num, text):
        r = c.post(f"/api/chapters/{num}/start", headers=H(8))
        assert r.status_code == 403 and text in r.json()["detail"], r.text

    assert locks() == {1: None, 2: 1, 3: 1, 6: 1, 21: 1}
    _solve(c, 8, 1, _key(1, wrong=4))  # 6/10 yetmaydi
    refused(2, "Avval 1-variantni qayta ishlang: kamida 7 ta")
    _solve(c, 8, 1, _key(1, wrong=3))  # 7/10 yetadi
    assert locks() == {1: None, 2: None, 3: 2, 6: 2, 21: 2}
    refused(3, "Avval 2-variantni ishlang: kamida 7 ta")
    refused(6, "Avval 2-variantni ishlang")
    assert c.get("/api/chapters/3/test", headers=H(8)).json()["locked"]["num"] == 2
    _solve(c, 8, 1, _key(1, wrong=10))  # keyingi yomon natija ochilganini yopmaydi
    _solve(c, 8, 2, _key(2))
    _solve(c, 8, 3, _key(3))
    assert locks()[6] is None  # 4 va 5 admin tomonidan yopiq: yo'lni to'smaydi
    assert all(x["locked"] is None for x in c.get("/api/chapters", headers=ADMIN).json())


def test_privacy_page(c):
    r = c.get("/privacy")
    assert r.status_code == 200 and "Maxfiylik siyosati" in r.text
    assert "{{" not in r.text and "+998 91 082 48 82" in r.text and "tel:+998910824882" in r.text
    assert "https://t.me/mezon_kitoblari" in r.text


def test_archived_tests_hidden(c):
    """Eski kitob testlari (1001+) hech qayerda ko'rinmaydi, reytingga ham kirmaydi."""
    import asyncio

    from app.db import Session
    from app.models import Attempt, Chapter, Question, User, utcnow
    from sqlalchemy import select

    vid = _upload_video(c, 21)

    async def add():
        async with Session() as s:
            ch = Chapter(num=1001, title="Eski", published=True, questions=[Question(num=1, image="x", answer="a", video_id=vid)])
            s.add(ch)
            await s.flush()
            u = (await s.execute(select(User).where(User.tg_id == 2))).scalar_one()
            s.add(Attempt(user_id=u.id, chapter_id=ch.id, question_ids=[ch.questions[0].id], score=500, total=500, finished_at=utcnow()))
            await s.commit()

    asyncio.run(add())
    for h in (ADMIN, H(2)):
        assert 1001 not in [x["num"] for x in c.get("/api/chapters", headers=h).json()]
        assert 1001 not in [x["chapter"] for x in c.get("/api/videos", headers=h).json()["chapters"]]
        assert c.post("/api/chapters/1001/start", headers=h).status_code == 404
    assert 1001 not in [x["num"] for x in c.get("/api/admin/chapters", headers=ADMIN).json()]
    assert c.patch("/api/admin/chapters/1001", headers=ADMIN, json={"published": True}).status_code == 404
    assert 1001 not in [x["chapter"] for x in c.get("/api/attempts", headers=H(2)).json()]
    assert all(x["score"] < 500 for x in c.get("/api/rating", headers=H(2)).json()["top"])
    o = {"title": "Eski", "start_local": "2099-01-01T10:00", "duration_min": 10, "chapters": [1001], "count": 5, "announce": False}
    assert c.post("/api/admin/olympiads", headers=ADMIN, json=o).status_code == 422


def test_docker_image_has_seed():
    root = Path(__file__).parents[1]
    assert "COPY seed/variants.json ./seed/variants.json" in (root / "Dockerfile").read_text(encoding="utf-8")
    assert "seed" not in (root / ".dockerignore").read_text(encoding="utf-8").split()


def test_admin_stats_video_count_ignores_archive(c):
    """Arxivdagi eski test videolari "savolga video yuklangan" soniga qo'shilmaydi."""
    import asyncio

    from app.db import Session
    from app.models import ARCHIVE_OFFSET, Chapter, Question, Video

    before = c.get("/api/admin/stats", headers=ADMIN).json()
    assert before["questions"] == 1500

    async def run():
        async with Session() as s:
            v = Video(path="videos/eski.mp4", size=1, optimized=True)
            s.add(v)
            await s.flush()
            s.add(Chapter(num=ARCHIVE_OFFSET + 77, title="Eski", page=0,
                          questions=[Question(num=1, image="x.png", answer="a", video_id=v.id)]))
            await s.commit()

    asyncio.run(run())
    after = c.get("/api/admin/stats", headers=ADMIN).json()
    assert (after["videos"], after["questions"]) == (before["videos"], 1500)
