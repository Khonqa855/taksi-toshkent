import asyncio
import html
import os
import random
import sqlite3
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict

from aiohttp import web
from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    TelegramObject,
)

# --- SOZLAMALAR ---
BOT_NAME = "Taksi Toshkent Mod Boti 🚕"

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "2021589980"))

CARD_NUMBER = "4073 4200 1546 5473"
CARD_HOLDER = "R.K"
MOD_PRICE = "10 000 so‘m"

GAME_MODS: dict[str, str] = {
    "Taksi Toshkent": "https://cloud.mail.ru/public/3nMW/zssfvi1cG",
    "Car Parking": "https://cloud.mail.ru/public/3nMW/zssfvi1cG",
    "Clash of Clans": "https://happymod.cloud/null-mod/com.supercell.clashofclans/",
    "Dream League Soccer": "https://happymod.cloud/null-mod/com.firsttouchgames.dls7/",
    "8 Ball Pool": "https://happymod.cloud/null-mod/com.miniclip.eightballpool/",
}

CHANNEL_URL = "https://t.me/taksi_toshkent_n1"
CHAT_URL = "https://t.me/+B_ertA8edFkwOTcy"
CONTACT_HANDLE = "@taksi_toshkent_n1"
ADMIN_HANDLE = "@OtabekWeb"

START_STICKER_ID = ""
ORDER_STICKER_ID = ""
QUESTION_STICKER_ID = ""

MENU_BUTTONS = [
    "🎮 O‘yin modlari (10 ming)",
    "💳 To‘lov rekvizitlari",
    "❓ Savol berish",
    "🏆 Kanal va hurmat",
    "📊 Haftalik reyting",
]

CANCEL_BUTTON = "❌ Bekor qilish"

WELCOME_TEXT = (
    "🚕 <b>Taksi Toshkent Mod Boti</b>\n\n"
    "Assalomu alaykum, hurmatli mehmon!\n"
    "Kerakli bo‘limni pastdagi menyudan tanlang 👇"
)

GAMES_MENU_TEXT = (
    "🎮 <b>O‘yin modlari katalogi</b>\n\n"
    f"💰 Narx: <b>{MOD_PRICE}</b>\n"
    "Quyidagi o‘yinlardan birini tanlang 👇"
)

GAME_SELECTED_TEXT = (
    "🎮 <b>{game_name} — Mod buyurtma</b>\n\n"
    f"💰 Narx: <b>{MOD_PRICE}</b>\n"
    f"💳 Karta: <code>{CARD_NUMBER}</code>\n"
    f"👤 Egasi: <b>{CARD_HOLDER}</b>\n\n"
    "To‘lov amalga oshirilgach, chek (rasm yoki izoh) ni shu yerga yuboring 👇"
)

BUY_ACCEPTED_VARIANTS = [
    (
        "✅ <b>To‘lov cheki qabul qilindi!</b>\n\n"
        f"Tekshiruvdan so‘ng mod havolasi <b>{ADMIN_HANDLE}</b> orqali yuboriladi 🙏"
    ),
    (
        "🧾 <b>Arizangiz ro‘yxatga olindi!</b>\n\n"
        f"Chek ko‘rib chiqilgach, <b>{ADMIN_HANDLE}</b> siz bilan bog‘lanib havolani beradi."
    ),
]

CANCELLED_TEXT = (
    "↩️ <b>Amal bekor qilindi.</b>\n\n"
    "Asosiy menyuga qaytdingiz 👇"
)

CARD_INFO_TEXT = (
    "💳 <b>To‘lov rekvizitlari</b>\n\n"
    f"🔢 Karta raqami: <code>{CARD_NUMBER}</code>\n"
    f"👤 Karta egasi: <b>{CARD_HOLDER}</b>\n"
    f"💰 Mod narxi: <b>{MOD_PRICE}</b>"
)

QUESTION_PROMPT_TEXT = (
    "❓ <b>Savol yuborish</b>\n\n"
    "Savolingizni batafsil yozib qoldiring 💬\n"
    f"Bog‘lanish uchun admin: {ADMIN_HANDLE}"
)

QUESTION_ACCEPTED_VARIANTS = [
    (
        "📩 <b>Savolingiz qabul qilindi!</b>\n\n"
        "Murojaatingiz adminga yuborildi, tez orada javob beramiz 🙏"
    ),
    (
        "✅ <b>Xabaringiz yetkazildi!</b>\n\n"
        "Savolingiz ko‘rib chiqilmoqda, javob shu yerda paydo bo‘ladi."
    ),
    (
        "📨 <b>Murojaat yuborildi!</b>\n\n"
        "Qisqa fursatda javob qaytaramiz, kutganingiz uchun rahmat."
    ),
]

RESPECT_TEXT = (
    "🏆 <b>Taksi Toshkent Hamjamiyati</b>\n\n"
    "Barcha obunachilar va o‘yinchilarga katta hurmat 🚕\n"
    f"📢 Kanal: {CONTACT_HANDLE}\n"
    f"👤 Admin: {ADMIN_HANDLE}"
)

# --- BOT MANTIQI ---
if not BOT_TOKEN:
    raise ValueError(
        "BOT_TOKEN ko‘rsatilmadi! Muhit o‘zgaruvchisiga yoki BOT_TOKEN ga tokenni kiriting."
    )

GAME_BUTTONS = list(GAME_MODS.keys())
ALL_NAV_BUTTONS = set(MENU_BUTTONS) | set(GAME_BUTTONS) | {CANCEL_BUTTON}

REPLY_TARGET_USERS: dict[int, int] = {}
MAX_REPLY_MAP_SIZE = 5000


# ==================================================
# HAFTALIK FAOLLIK REYTINGI
# ==================================================

RATING_DB_PATH = os.getenv("RATING_DB_PATH", "weekly_rating.sqlite3")


def init_rating_db() -> None:
    with sqlite3.connect(RATING_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS weekly_activity (
                week_key TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (week_key, user_id)
            )
            """
        )
        conn.commit()


def current_week_key() -> str:
    now = datetime.now()
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


def record_user_activity(message: Message) -> None:
    user = message.from_user

    if not user or user.id == ADMIN_ID or user.is_bot:
        return

    full_name = user.full_name or "Foydalanuvchi"
    username = user.username or ""

    with sqlite3.connect(RATING_DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO weekly_activity
                (week_key, user_id, full_name, username, message_count)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(week_key, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                message_count = weekly_activity.message_count + 1
            """,
            (current_week_key(), user.id, full_name, username),
        )
        conn.commit()


def get_weekly_leaders(limit: int = 10) -> list[tuple[int, str, str, int]]:
    with sqlite3.connect(RATING_DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT user_id, full_name, username, message_count
            FROM weekly_activity
            WHERE week_key = ?
            ORDER BY message_count DESC, full_name COLLATE NOCASE ASC
            LIMIT ?
            """,
            (current_week_key(), limit),
        ).fetchall()

    return rows


init_rating_db()


def remember_reply_target(admin_message_id: int, target_user_id: int) -> None:
    REPLY_TARGET_USERS[admin_message_id] = target_user_id

    while len(REPLY_TARGET_USERS) > MAX_REPLY_MAP_SIZE:
        oldest_key = next(iter(REPLY_TARGET_USERS))
        REPLY_TARGET_USERS.pop(oldest_key, None)


class UserFlow(StatesGroup):
    waiting_payment = State()
    waiting_question = State()


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=MENU_BUTTONS[0])],
            [KeyboardButton(text=MENU_BUTTONS[1]), KeyboardButton(text=MENU_BUTTONS[2])],
            [KeyboardButton(text=MENU_BUTTONS[3])],
            [KeyboardButton(text=MENU_BUTTONS[4])],
        ],
        resize_keyboard=True,
    )


def games_menu() -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=game_name)] for game_name in GAME_BUTTONS]
    rows.append([KeyboardButton(text=CANCEL_BUTTON)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def cancel_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CANCEL_BUTTON)]],
        resize_keyboard=True,
    )


def community_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kanalga o‘tish", url=CHANNEL_URL)],
            [InlineKeyboardButton(text="💬 Chatga kirish", url=CHAT_URL)],
        ]
    )


async def send_sticker_safe(message: Message, sticker_id: str) -> None:
    if sticker_id:
        await message.answer_sticker(sticker=sticker_id)


def user_info_text(message: Message) -> str:
    user = message.from_user

    if not user:
        return "👤 <b>Noma'lum foydalanuvchi</b>"

    full_name = html.escape(user.full_name or "Foydalanuvchi")
    username = f"@{html.escape(user.username)}" if user.username else "yo‘q"

    return f"👤 <b>{full_name}</b> ({username})\n🆔 ID: <code>{user.id}</code>"


def describe_user_input(message: Message) -> str:
    if message.text:
        return html.escape(message.text)

    if message.caption:
        return f"[{message.content_type}] {html.escape(message.caption)}"

    return f"[{message.content_type}]"


async def notify_admin_with_reply_map(
    bot: Bot, source_message: Message, notice_html: str
) -> None:
    if not source_message.from_user or source_message.from_user.id == ADMIN_ID:
        return

    sent = await bot.send_message(chat_id=ADMIN_ID, text=notice_html)
    remember_reply_target(sent.message_id, source_message.from_user.id)

    if not source_message.text:
        forwarded = await source_message.forward(chat_id=ADMIN_ID)
        remember_reply_target(forwarded.message_id, source_message.from_user.id)


async def send_admin_reply_payload(
    bot: Bot, target_user_id: int, reply_msg: Message
) -> bool:

    header = "📩 <b>Admin javobi:</b>"

    if reply_msg.text:
        safe_text = html.escape(reply_msg.text)
        await bot.send_message(
            chat_id=target_user_id,
            text=f"{header}\n\n{safe_text}"
        )
        return True

    if reply_msg.photo:
        caption = (
            f"{header}\n\n{html.escape(reply_msg.caption)}"
            if reply_msg.caption
            else header
        )

        await bot.send_photo(
            chat_id=target_user_id,
            photo=reply_msg.photo[-1].file_id,
            caption=caption,
        )
        return True

    if reply_msg.document:
        caption = (
            f"{header}\n\n{html.escape(reply_msg.caption)}"
            if reply_msg.caption
            else header
        )

        await bot.send_document(
            chat_id=target_user_id,
            document=reply_msg.document.file_id,
            caption=caption,
        )
        return True

    return False


# ==================================================
# ADMIN FAOLLIK MIDDLEWARE
# ==================================================

class AdminActivityMiddleware(BaseMiddleware):

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:

        if not isinstance(event, Message):
            return await handler(event, data)

        bot: Bot | None = data.get("bot")

        is_monitored_user = bool(
            ADMIN_ID and bot and event.from_user and event.from_user.id != ADMIN_ID
        )

        if not is_monitored_user or bot is None:
            return await handler(event, data)

        # Haftalik reyting uchun foydalanuvchi faolligini hisoblash
        record_user_activity(event)

        bot_replies: list[str] = []
        original_send_message = bot.send_message

        async def tracked_send_message(*args: Any, **kwargs: Any) -> Message:
            sent = await original_send_message(*args, **kwargs)

            if sent.chat.id == event.chat.id:
                text_val = sent.text or sent.caption or f"[{sent.content_type}]"
                bot_replies.append(text_val)

            return sent

        bot.send_message = tracked_send_message  # type: ignore[method-assign]

        try:
            return await handler(event, data)

        finally:
            bot.send_message = original_send_message  # type: ignore[method-assign]

            user_said = describe_user_input(event)

            if bot_replies:
                formatted_replies = "\n---\n".join(
                    html.escape(r) for r in bot_replies
                )
                bot_said_block = f"🤖 <b>Bot javobi:</b>\n{formatted_replies}"
            else:
                bot_said_block = (
                    "🤖 <b>Bot javobi:</b> "
                    "<i>(qo‘shimcha matn yo‘q)</i>"
                )

            log_text = (
                "👁 <b>Faollik jurnali</b>\n"
                f"{user_info_text(event)}\n\n"
                f"💬 <b>Foydalanuvchi:</b>\n{user_said}\n\n"
                f"{bot_said_block}\n\n"
                "<i>Javob yozish uchun ushbu xabarga Reply qiling.</i>"
            )

            if len(log_text) > 4000:
                log_text = log_text[:3990] + "\n..."

            sent_log = await original_send_message(
                chat_id=ADMIN_ID,
                text=log_text
            )

            if event.from_user:
                remember_reply_target(sent_log.message_id, event.from_user.id)

            if not event.text:
                forwarded = await event.forward(chat_id=ADMIN_ID)

                if event.from_user:
                    remember_reply_target(
                        forwarded.message_id,
                        event.from_user.id
                    )


dp = Dispatcher()
dp.message.outer_middleware(AdminActivityMiddleware())


# ==================================================
# ADMIN BUYRUQLARI
# ==================================================

@dp.message(F.from_user.id == ADMIN_ID, Command("mod"))
async def admin_get_mod_link(message: Message) -> None:

    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2 or not parts[1].strip():
        available = "\n".join(
            f"• <code>{name}</code>" for name in GAME_MODS
        )

        await message.answer(
            "🔗 <b>Mod havolasini olish:</b>\n"
            "Foydalanish: <code>/mod O'yin nomi</code>\n\n"
            f"Mavjud o‘yinlar:\n{available}"
        )
        return

    query = parts[1].strip().lower()

    matched = next(
        (
            (name, url)
            for name, url in GAME_MODS.items()
            if query in name.lower()
        ),
        None,
    )

    if not matched:
        await message.answer(
            "⚠️ Bunday nomli o‘yin topilmadi. "
            "<code>/mod</code> deb yozib ro‘yxatni ko‘ring."
        )
        return

    game_name, mod_url = matched

    await message.answer(
        f"🎮 <b>{html.escape(game_name)}</b>\n"
        f"🔗 Havola: {html.escape(mod_url)}"
    )


@dp.message(F.from_user.id == ADMIN_ID, Command("reyting"))
async def admin_weekly_rating(message: Message) -> None:

    leaders = get_weekly_leaders(20)

    if not leaders:
        await message.answer(
            "Bu hafta hali reyting uchun faollik qayd etilmadi."
        )
        return

    lines = [
        "🏆 <b>ADMIN: HAFTALIK REYTING</b>",
        ""
    ]

    for index, (user_id, full_name, username, count) in enumerate(
        leaders,
        start=1
    ):
        safe_name = html.escape(full_name)
        mention = f"@{html.escape(username)}" if username else "username yo‘q"

        lines.append(
            f"{index}. {safe_name} ({mention}) — "
            f"<b>{count}</b> ta xabar "
            f"[ID: <code>{user_id}</code>]"
        )

    await message.answer("\n".join(lines))


@dp.message(F.from_user.id == ADMIN_ID, F.reply_to_message)
async def admin_reply_to_user(message: Message, bot: Bot) -> None:

    if not message.reply_to_message:
        return

    target_user_id = REPLY_TARGET_USERS.get(
        message.reply_to_message.message_id
    )

    if not target_user_id:
        await message.answer(
            "⚠️ <b>Javob yuborib bo‘lmadi:</b> "
            "ushbu xabar egasi topilmadi "
            "(bot qayta ishga tushgan bo‘lishi mumkin)."
        )
        return

    try:
        sent_ok = await send_admin_reply_payload(
            bot,
            target_user_id,
            message
        )

        if not sent_ok:
            await message.answer(
                "⚠️ Javobni matn, rasm yoki fayl ko‘rinishida yuboring."
            )
            return

        await message.answer(
            "✅ <b>Javobingiz foydalanuvchiga yuborildi.</b>"
        )

    except Exception as exc:
        await message.answer(
            f"❌ <b>Yuborishda xatolik:</b> "
            f"<code>{html.escape(str(exc))}</code>"
        )


# ==================================================
# FOYDALANUVCHI OQIMI
# ==================================================

@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:

    await state.clear()
    await send_sticker_safe(message, START_STICKER_ID)

    if message.from_user and message.from_user.id == ADMIN_ID:
        await message.answer(
            f"{WELCOME_TEXT}\n\n"
            "🛠 <b>Admin rejimi faol:</b> foydalanuvchi xabariga "
            "<b>Reply</b> qilib javob bering yoki "
            "<code>/mod</code> buyrug‘idan foydalaning.",
            reply_markup=main_menu(),
        )
        return

    await message.answer(
        WELCOME_TEXT,
        reply_markup=main_menu()
    )


@dp.message(F.text == CANCEL_BUTTON)
async def cancel_action(message: Message, state: FSMContext) -> None:

    await state.clear()

    await message.answer(
        CANCELLED_TEXT,
        reply_markup=main_menu()
    )


@dp.message(F.text == MENU_BUTTONS[0])
async def show_games(message: Message, state: FSMContext) -> None:

    await state.clear()

    await message.answer(
        GAMES_MENU_TEXT,
        reply_markup=games_menu()
    )


@dp.message(F.text.in_(GAME_BUTTONS))
async def select_game(message: Message, state: FSMContext) -> None:

    game_name = message.text or ""

    await state.update_data(selected_game=game_name)
    await state.set_state(UserFlow.waiting_payment)

    await message.answer(
        GAME_SELECTED_TEXT.format(
            game_name=html.escape(game_name)
        ),
        reply_markup=cancel_menu(),
    )


@dp.message(
    UserFlow.waiting_payment,
    ~F.text.in_(ALL_NAV_BUTTONS)
)
async def buy_mod_finish(
    message: Message,
    state: FSMContext,
    bot: Bot
) -> None:

    data = await state.get_data()

    selected_game = html.escape(
        str(data.get("selected_game") or "Noma'lum")
    )

    await state.clear()

    payment_notice = (
        "💳 <b>Yangi to‘lov arizasi</b>\n"
        f"{user_info_text(message)}\n"
        f"🎮 Tanlangan o‘yin: <b>{selected_game}</b>\n"
        f"📝 Ma'lumot: {describe_user_input(message)}\n\n"
        "<i>Javob berish uchun ushbu xabarga Reply qiling.</i>"
    )

    await notify_admin_with_reply_map(
        bot,
        message,
        payment_notice
    )

    await send_sticker_safe(message, ORDER_STICKER_ID)

    await message.answer(
        random.choice(BUY_ACCEPTED_VARIANTS),
        reply_markup=main_menu()
    )


@dp.message(F.text == MENU_BUTTONS[1])
async def show_card(message: Message, state: FSMContext) -> None:

    await state.clear()

    await message.answer(
        CARD_INFO_TEXT,
        reply_markup=main_menu()
    )


@dp.message(F.text == MENU_BUTTONS[2])
async def ask_question(message: Message, state: FSMContext) -> None:

    await state.set_state(UserFlow.waiting_question)

    await message.answer(
        QUESTION_PROMPT_TEXT,
        reply_markup=cancel_menu()
    )


@dp.message(
    UserFlow.waiting_question,
    ~F.text.in_(ALL_NAV_BUTTONS)
)
async def receive_question(
    message: Message,
    state: FSMContext,
    bot: Bot
) -> None:

    await state.clear()

    question_notice = (
        "❓ <b>Yangi savol</b>\n"
        f"{user_info_text(message)}\n\n"
        f"💬 <b>Matn:</b>\n{describe_user_input(message)}\n\n"
        "<i>Javob berish uchun ushbu xabarga Reply qiling.</i>"
    )

    await notify_admin_with_reply_map(
        bot,
        message,
        question_notice
    )

    await send_sticker_safe(message, QUESTION_STICKER_ID)

    await message.answer(
        random.choice(QUESTION_ACCEPTED_VARIANTS),
        reply_markup=main_menu()
    )


# ==================================================
# HAFTALIK REYTING BO'LIMI
# ==================================================

@dp.message(F.text == MENU_BUTTONS[4])
async def show_weekly_rating(
    message: Message,
    state: FSMContext
) -> None:

    await state.clear()

    leaders = get_weekly_leaders(10)

    if not leaders:
        await message.answer(
            "📊 <b>Haftalik reyting</b>\n\n"
            "Hozircha bu hafta faollik qayd etilmadi.\n"
            "Botda faol bo‘ling va reytingga kiring! 🚕",
            reply_markup=main_menu(),
        )
        return

    lines = [
        "📊 <b>HAFTALIK REYTING</b>",
        "",
        "🏆 Bu hafta eng faol ishtirokchilar:",
        "",
    ]

    medals = ["🥇", "🥈", "🥉"]

    for index, (user_id, full_name, username, count) in enumerate(
        leaders,
        start=1
    ):

        medal = medals[index - 1] if index <= 3 else f"{index}."
        safe_name = html.escape(full_name)

        mention = (
            f"@{html.escape(username)}"
            if username
            else f"<code>{user_id}</code>"
        )

        lines.append(
            f"{medal} <b>{safe_name}</b> — {mention}"
        )

        lines.append(
            f"   💬 Faollik: <b>{count}</b>"
        )

    lines.extend([
        "",
        "🎁 Hafta yakunida eng faol ishtirokchi va reyting yetakchisiga "
        "Taksi Toshkent MOD sovg‘a qilinadi!",
        "",
        "🔥 Faol bo‘ling — keyingi g‘olib siz bo‘lishingiz mumkin!",
    ])

    await message.answer(
        "\n".join(lines),
        reply_markup=main_menu()
    )


# ==================================================
# KANAL VA HURMAT
# ==================================================

@dp.message(F.text == MENU_BUTTONS[3])
async def show_respect(
    message: Message,
    state: FSMContext
) -> None:

    await state.clear()

    await message.answer(
        RESPECT_TEXT,
        reply_markup=community_keyboard()
    )


# ==================================================
# RENDER WEB SERVICE HTTP SERVER
# ==================================================

async def health_handler(request: web.Request) -> web.Response:

    return web.Response(
        text="Taksi Toshkent Mod Boti ishlamoqda"
    )


async def start_web_server() -> web.AppRunner:

    app = web.Application()

    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)

    await runner.setup()

    port = int(os.getenv("PORT", "8080"))

    site = web.TCPSite(
        runner,
        "0.0.0.0",
        port
    )

    await site.start()

    return runner


# ==================================================
# BOTNI ISHGA TUSHIRISH
# ==================================================

async def main() -> None:

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML
        )
    )

    runner = await start_web_server()

    try:
        await bot.delete_webhook(drop_pending_updates=True)

        await dp.start_polling(bot)

    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
