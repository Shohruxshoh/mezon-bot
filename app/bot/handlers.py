from contextlib import suppress

from aiogram import BaseMiddleware, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from sqlalchemy import select

from ..config import PLAN_NAMES, REGIONS, settings
from ..db import Session, get_settings
from ..models import Order, Payment, User
from ..services import membership, notify
from ..services.membership import handle
from ..services.sales import attach_receipt, create_order, decide_payment
from ..utils import clean_name, esc, money, normalize_phone, pretty_phone
from .core import webapp_url

router = Router()

BTN_APP = "📱 MEZON ilovasi"
BTN_ORDER = "📚 Kitob buyurtma qilish"
BTN_CONTACT = "☎️ Aloqa"


class OrderForm(StatesGroup):
    first_name = State()
    last_name = State()
    phone = State()
    region = State()
    quantity = State()


def main_menu() -> ReplyKeyboardMarkup:
    # Pastki klaviaturadan ochilgan Mini App'ga Telegram foydalanuvchi ma'lumotini (initData) bermaydi,
    # shuning uchun bu oddiy tugma: bosilganda bot inline "Ilovani ochish" tugmasini yuboradi.
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_APP)],
            [KeyboardButton(text=BTN_ORDER), KeyboardButton(text=BTN_CONTACT)],
        ],
        resize_keyboard=True,
    )


def app_kb(text: str = "📱 Ilovani ochish", route: str = "") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=text, web_app=WebAppInfo(url=webapp_url(route)))]]
    )


def region_kb() -> InlineKeyboardMarkup:
    rows, row = [], []
    for i, r in enumerate(REGIONS):
        row.append(InlineKeyboardButton(text=r.replace(" viloyati", "").replace(" Respublikasi", ""), callback_data=f"reg:{i}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def qty_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=f"{n} ta", callback_data=f"qty:{n}") for n in (1, 2, 3, 5)]]
    )


async def get_user(s, tg) -> User:
    u = (await s.execute(select(User).where(User.tg_id == tg.id))).scalar_one_or_none()
    if u is None:
        u = User(tg_id=tg.id, username=tg.username, tg_name=tg.full_name)
        s.add(u)
    u.bot_started = True
    await s.commit()
    return u


# ---------- Majburiy obuna ----------

FOLLOW_CHECK = "follow_check"


def follow_kb(info: dict, tg_id: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="📢 Telegram kanalga obuna bo'lish", url=info["telegram_url"])]]
    if info["instagram_url"]:
        rows.append([InlineKeyboardButton(text="📷 Instagram sahifaga obuna bo'lish", url=membership.ig_link(tg_id))])
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data=FOLLOW_CHECK)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


FOLLOW_TEXT = (
    "Botdan foydalanish uchun quyidagi ikkala sahifamizga ham obuna bo'ling 👇\n\n"
    "Obuna bo'lgach, <b>✅ Tekshirish</b> tugmasini bosing."
)


class FollowGate(BaseMiddleware):
    """Shaxsiy chatda obuna bo'lmagan foydalanuvchiga faqat obuna xabari chiqadi."""

    async def __call__(self, handler, event, data):
        user, chat = data.get("event_from_user"), data.get("event_chat")
        if user is None or chat is None or chat.type != "private":
            return await handler(event, data)  # admin guruhidagi tugmalar va h.k.
        if isinstance(event, CallbackQuery) and event.data == FOLLOW_CHECK:
            return await handler(event, data)
        if isinstance(event, Message) and (event.text or "").startswith("/id"):
            return await handler(event, data)
        async with Session() as s:
            cfg = await get_settings(s)
            u = await get_user(s, user)  # bot_started: keyin xabar yuborish mumkin bo'lsin
            ok = (await membership.check(u, cfg))["ok"]
        if ok:
            return await handler(event, data)
        if isinstance(event, CallbackQuery):
            await event.answer("Avval sahifalarimizga obuna bo'ling", show_alert=True)
        elif state := data.get("state"):
            await state.clear()
        await data["bot"].send_message(
            chat.id, FOLLOW_TEXT, reply_markup=follow_kb(membership.links(cfg), user.id), disable_web_page_preview=True
        )


router.message.outer_middleware(FollowGate())
router.callback_query.outer_middleware(FollowGate())


@router.chat_member()
async def member_changed(e: ChatMemberUpdated):
    """Kanalga kirdi yoki chiqdi: eslab qolingan holat darhol bekor bo'ladi. (Bot kanalda admin bo'lsa keladi.)"""
    membership.forget(e.new_chat_member.user.id)


@router.callback_query(F.data == FOLLOW_CHECK)
async def follow_check(c: CallbackQuery):
    async with Session() as s:
        cfg = await get_settings(s)
        st = await membership.check(await get_user(s, c.from_user), cfg, fresh=True)
    if not st["ok"]:
        if not st["telegram"]:
            text = "Siz hali Telegram kanalga obuna bo'lmagansiz. Obuna bo'lib, qayta bosing."
        else:
            text = "Instagram sahifamizga ham obuna bo'ling: «📷 Instagram» tugmasini bosing, keyin qayta tekshiring."
        await c.answer(text, show_alert=True)
        if isinstance(c.message, Message):  # eski xabardagi Instagram havolasi bosilganini bildirmaydi: yangilaymiz
            with suppress(TelegramBadRequest):  # tugmalar allaqachon yangi
                await c.message.edit_reply_markup(reply_markup=follow_kb(membership.links(cfg), c.from_user.id))
        return
    await c.answer("Rahmat! ✅")
    if isinstance(c.message, Message):  # 48 soatdan eski xabarni tahrirlab bo'lmaydi
        await c.message.edit_text("✅ Obuna tasdiqlandi.")
    await welcome(c.bot, c.from_user.id, c.from_user.first_name)


async def welcome(bot, chat_id: int, first_name: str):
    await bot.send_message(
        chat_id,
        f"Assalomu alaykum, {esc(first_name)}! 👋\n\n"
        "<b>MEZON</b> — 3, 4, 5-sinf o'quvchilarini Prezident maktablari, al-Xorazmiy va "
        "Mirzo Ulug'bek maktablari imtihonlariga tayyorlovchi matematika kitobi.\n\n"
        "Ilovada:\n"
        "✏️ kitobdagi testlar\n"
        "🎬 har bir savolning video yechimi\n"
        "🏆 olimpiadalar va reyting\n"
        "📚 kitobni buyurtma qilish",
        reply_markup=main_menu(),
    )
    await bot.send_message(chat_id, "Boshlash uchun ilovani oching 👇", reply_markup=app_kb())


# ---------- /start ----------

@router.message(CommandStart())
async def start(m: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    async with Session() as s:
        user = await get_user(s, m.from_user)
        arg = command.args or ""
        if settings.subscriptions and arg.startswith("pay_") and arg[4:].isdigit():
            p = await s.get(Payment, int(arg[4:]))
            if p and p.user_id == user.id and p.status == "new":
                cfg = await get_settings(s)
                await m.answer(
                    f"🧾 <b>{PLAN_NAMES[p.plan]} obuna</b> — {money(p.amount)}\n\n"
                    f"Karta: <code>{esc(cfg['card_number'])}</code>\n{esc(cfg['card_holder'])}\n\n"
                    "To'lovni qilgach, <b>chek rasmini (skrinshot) shu yerga yuboring</b>. "
                    "Admin tekshirib, obunani faollashtiradi.",
                    reply_markup=main_menu(),
                )
                return
        if arg == "order":
            await m.answer("Kitob buyurtmasi", reply_markup=main_menu())
            await begin_order(m, state, user)
            return
    await welcome(m.bot, m.chat.id, m.from_user.first_name)


@router.message(Command("id"))
async def chat_id(m: Message):
    await m.answer(f"Chat ID: <code>{m.chat.id}</code>\nSizning ID: <code>{m.from_user.id}</code>")


@router.message(Command("admin"))
async def admin(m: Message):
    if m.from_user.id not in settings.admin_ids:
        return
    if m.chat.type == "private":
        await m.answer("Admin panel", reply_markup=app_kb("⚙️ Admin panel", "admin"))
    else:
        await m.answer("Admin panel faqat bot bilan shaxsiy chatda ochiladi.")


@router.message(F.text == BTN_APP)
async def open_app(m: Message):
    await m.answer("Ilovani ochish uchun bosing 👇", reply_markup=app_kb())


@router.message(F.text == BTN_CONTACT)
async def contact(m: Message):
    async with Session() as s:
        cfg = await get_settings(s)
    tg = handle(cfg["contact_telegram"])
    ig = handle(cfg["instagram"])
    await m.answer(
        f"📞 {esc(cfg['contact_phone'])}\n"
        f'✈️ Telegram kanal: <a href="https://t.me/{esc(tg)}">@{esc(tg)}</a>\n'
        f'📷 Instagram: <a href="https://www.instagram.com/{esc(ig)}/">@{esc(ig)}</a>\n\n'
        f"Kitob narxi: <b>{money(cfg['book_price'])}</b>",
        disable_web_page_preview=True,
    )


# ---------- Buyurtma ----------

@router.message(F.text == BTN_ORDER)
@router.message(Command("buyurtma"))
async def order_cmd(m: Message, state: FSMContext):
    async with Session() as s:
        user = await get_user(s, m.from_user)
    await begin_order(m, state, user)


async def begin_order(m: Message, state: FSMContext, user: User):
    await state.clear()
    if user.registered:
        await state.update_data(
            first_name=user.first_name, last_name=user.last_name, phone=user.phone, region=user.region
        )
        await state.set_state(OrderForm.quantity)
        kb = qty_kb()
        kb.inline_keyboard.append([InlineKeyboardButton(text="✏️ Boshqa ma'lumot kiritish", callback_data="ord_edit")])
        await m.answer(
            f"📚 <b>Kitob buyurtmasi</b>\n\n👤 {esc(user.full_name)}\n📞 {esc(pretty_phone(user.phone))}\n"
            f"📍 {esc(user.region)}\n\nNechta kitob kerak?",
            reply_markup=kb,
        )
        return
    await state.set_state(OrderForm.first_name)
    await m.answer("📚 <b>Kitob buyurtmasi</b>\n\nIsmingizni yozing:", reply_markup=ReplyKeyboardRemove())


@router.callback_query(F.data == "ord_edit")
async def order_edit(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(OrderForm.first_name)
    await c.message.answer("Ismingizni yozing:")
    await c.answer()


@router.message(OrderForm.first_name, F.text)
async def of_first(m: Message, state: FSMContext):
    await state.update_data(first_name=clean_name(m.text))
    await state.set_state(OrderForm.last_name)
    await m.answer("Familiyangizni yozing:")


@router.message(OrderForm.last_name, F.text)
async def of_last(m: Message, state: FSMContext):
    await state.update_data(last_name=clean_name(m.text))
    await state.set_state(OrderForm.phone)
    await m.answer(
        "Telefon raqamingizni yuboring (pastdagi tugma) yoki yozing: <code>+998 90 123 45 67</code>",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="📞 Raqamni yuborish", request_contact=True)]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )


@router.message(OrderForm.phone)
async def of_phone(m: Message, state: FSMContext):
    raw = m.contact.phone_number if m.contact else (m.text or "")
    phone = normalize_phone(raw)
    if not phone:
        await m.answer("Raqam noto'g'ri. Masalan: <code>+998 90 123 45 67</code>")
        return
    await state.update_data(phone=phone)
    await state.set_state(OrderForm.region)
    await m.answer("✅ Qabul qilindi", reply_markup=main_menu())
    await m.answer("Viloyatingizni tanlang:", reply_markup=region_kb())


@router.callback_query(OrderForm.region, F.data.startswith("reg:"))
async def of_region(c: CallbackQuery, state: FSMContext):
    region = REGIONS[int(c.data[4:])]
    await state.update_data(region=region)
    await state.set_state(OrderForm.quantity)
    await c.answer(region)
    # eski xabar o'rnida qoladi (tanlov ko'rinadi), keyingi savol yangi xabar bo'lib keladi
    await c.message.edit_text(f"📍 Viloyat: <b>{esc(region)}</b>")
    await c.message.answer("Nechta kitob kerak?", reply_markup=qty_kb())


@router.callback_query(OrderForm.quantity, F.data.startswith("qty:"))
async def of_qty(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    data["quantity"] = int(c.data[4:])
    await state.clear()
    async with Session() as s:
        user = await get_user(s, c.from_user)
        if not user.registered:  # botda kiritilgan ma'lumot ilova profiliga ham yoziladi
            user.first_name, user.last_name = data["first_name"], data["last_name"]
            user.phone, user.region = data["phone"], data["region"]
        o = await create_order(s, user, data, "bot")
        cfg = await get_settings(s)
    await c.answer("Qabul qilindi")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.message.answer(
        f"✅ <b>Buyurtmangiz qabul qilindi!</b> (#{o.id})\n\n"
        f"📚 MEZON × {o.quantity} ta — {money(int(cfg['book_price']) * o.quantity)}\n"
        f"👤 {esc(o.first_name)} {esc(o.last_name)}\n📞 {esc(pretty_phone(o.phone))}\n📍 {esc(o.region)}\n\n"
        "Tez orada siz bilan bog'lanamiz."
    )


@router.message(OrderForm.first_name)
@router.message(OrderForm.last_name)
async def of_text_only(m: Message):
    await m.answer("Iltimos, matn ko'rinishida yozing.")


# ---------- Chek (obuna to'lovi) ----------

# Obuna o'chiq bo'lsa (SUBSCRIPTIONS=0), bu handler ishlamaydi: rasm oddiy xabar kabi qabul qilinadi
@router.message(F.chat.type == "private", F.photo | F.document, F.func(lambda _: settings.subscriptions))
async def receipt(m: Message):
    async with Session() as s:
        user = await get_user(s, m.from_user)
        p = (
            await s.execute(
                select(Payment)
                .where(Payment.user_id == user.id, Payment.status == "new")
                .order_by(Payment.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not p:
            await m.answer(
                "Obuna uchun avval ilovada rejani tanlang, so'ng chekni yuboring.", reply_markup=app_kb("💎 Obuna", "subscribe")
            )
            return
        is_photo = bool(m.photo)
        file_id = m.photo[-1].file_id if is_photo else m.document.file_id
        await attach_receipt(s, p, user, file_id, is_photo)
    await m.answer("🧾 Chek qabul qilindi. Admin tekshirgach, obunangiz faollashadi (odatda 1 soat ichida).")


# ---------- Admin tugmalari ----------

def is_admin_cb(c: CallbackQuery) -> bool:
    return c.from_user.id in settings.admin_ids


@router.callback_query(F.data.startswith("ord:"))
async def order_status(c: CallbackQuery):
    if not is_admin_cb(c):
        await c.answer("Faqat admin uchun", show_alert=True)
        return
    _, status, oid = c.data.split(":")
    async with Session() as s:
        o = await s.get(Order, int(oid))
        if not o:
            await c.answer("Topilmadi")
            return
        o.status = status
        await s.commit()
    await c.message.edit_text(
        notify.order_text(o) + f"\n<i>{esc(c.from_user.full_name)}</i>", reply_markup=notify.order_kb(o)
    )
    await c.answer("Saqlandi")


@router.callback_query(F.data.startswith("pay:"))
async def payment_decide(c: CallbackQuery):
    if not is_admin_cb(c):
        await c.answer("Faqat admin uchun", show_alert=True)
        return
    _, act, pid = c.data.split(":")
    async with Session() as s:
        p = await s.get(Payment, int(pid))
        if not p:
            await c.answer("Topilmadi")
            return
        err = await decide_payment(s, p, act == "ok")
        if err:
            await c.answer(err, show_alert=True)
            return
        user = await s.get(User, p.user_id)
        text = notify.payment_text(p, user) + f"\n<i>{esc(c.from_user.full_name)}</i>"
    if c.message.photo or c.message.document:
        await c.message.edit_caption(caption=text, reply_markup=None)
    else:
        await c.message.edit_text(text, reply_markup=None)
    await c.answer("Tasdiqlandi" if act == "ok" else "Rad etildi")


@router.message(F.chat.type == "private")
async def fallback(m: Message):
    async with Session() as s:
        await get_user(s, m.from_user)
    await m.answer("Quyidagi tugmalardan foydalaning 👇", reply_markup=main_menu())
