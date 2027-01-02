from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64))
    tg_name: Mapped[str | None] = mapped_column(String(128))
    first_name: Mapped[str | None] = mapped_column(String(64))
    last_name: Mapped[str | None] = mapped_column(String(64))
    phone: Mapped[str | None] = mapped_column(String(32))
    region: Mapped[str | None] = mapped_column(String(64))
    bot_started: Mapped[bool] = mapped_column(Boolean, default=False)  # botga xabar yuborish mumkinmi
    ig_opened: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # Instagram tugmasini bosgan
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    @property
    def registered(self) -> bool:
        return bool(self.first_name and self.last_name and self.phone and self.region)

    @property
    def full_name(self) -> str:
        return f"{self.first_name or ''} {self.last_name or ''}".strip() or (self.tg_name or "")


ARCHIVE_OFFSET = 1000  # eski kitob testlari (1–25-bob) 1001–1025 raqamga o'tkazilgan: hech qayerda ko'rinmaydi


class Chapter(Base):
    """Test varianti (jadval nomi tarixiy)."""
    __tablename__ = "chapters"
    id: Mapped[int] = mapped_column(primary_key=True)
    num: Mapped[int] = mapped_column(Integer, unique=True)
    title: Mapped[str] = mapped_column(String(200))
    page: Mapped[int] = mapped_column(Integer, default=0)  # kitobdagi bet raqami
    # Test foydalanuvchilarga faqat admin ochganda ko'rinadi (kitob qiymatini saqlash uchun)
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    questions: Mapped[list["Question"]] = relationship(back_populates="chapter", order_by="Question.num")

    @classmethod
    def active(cls):
        """So'rov sharti: arxivdagi eski testlarsiz."""
        return cls.num <= ARCHIVE_OFFSET


class Video(Base):
    __tablename__ = "videos"
    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String(300))  # media_dir ga nisbatan
    title: Mapped[str | None] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    optimized: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # 720p + faststart
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("chapter_id", "num"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("chapters.id"))
    num: Mapped[int] = mapped_column(Integer)
    image: Mapped[str] = mapped_column(String(300))  # media_dir ga nisbatan
    answer: Mapped[str] = mapped_column(String(1))  # a/b/c/d
    video_id: Mapped[int | None] = mapped_column(ForeignKey("videos.id"))
    chapter: Mapped[Chapter] = relationship(back_populates="questions")
    video: Mapped[Video | None] = relationship()


class Olympiad(Base):
    __tablename__ = "olympiads"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    start_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    duration_min: Mapped[int] = mapped_column(Integer)
    question_ids: Mapped[list] = mapped_column(JSON, default=list)
    announced: Mapped[bool] = mapped_column(Boolean, default=False)
    reminded: Mapped[bool] = mapped_column(Boolean, default=False)
    started_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    results_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Attempt(Base):
    """Bob testi yoki olimpiada urinishi."""
    __tablename__ = "attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    chapter_id: Mapped[int | None] = mapped_column(ForeignKey("chapters.id"))
    olympiad_id: Mapped[int | None] = mapped_column(ForeignKey("olympiads.id"), index=True)
    question_ids: Mapped[list] = mapped_column(JSON, default=list)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)  # {"question_id": "a"}
    score: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    user: Mapped[User] = relationship()

    @property
    def duration_sec(self) -> int:
        if not self.finished_at:
            return 0
        return int((self.finished_at - self.started_at).total_seconds())


class VideoView(Base):
    """Bepul limitni sanash: bitta video bir oyda bir marta sanaladi."""
    __tablename__ = "video_views"
    __table_args__ = (UniqueConstraint("user_id", "video_id", "month"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"))
    month: Mapped[str] = mapped_column(String(7))  # "2026-12"
    free: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    plan: Mapped[str] = mapped_column(String(8))
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"))


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    plan: Mapped[str] = mapped_column(String(8))
    amount: Mapped[int] = mapped_column(Integer)
    receipt_file_id: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(16), default="new")  # new / pending / approved / rejected / cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    user: Mapped[User] = relationship()


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    phone: Mapped[str] = mapped_column(String(32))
    region: Mapped[str] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    comment: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="webapp")  # webapp / bot
    status: Mapped[str] = mapped_column(String(16), default="new")  # new / contacted / delivered / cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
