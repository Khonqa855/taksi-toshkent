import asyncio
import hashlib
import html
import io
import os
import random
import sqlite3
from typing import Any, Awaitable, Callable, Dict
from urllib.parse import quote

from aiohttp import web
from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    TelegramObject,
)

# --- SOZLAMALAR (CONFIG QISMI) ---
BOT_NAME = "Taksi Toshkent Mod Boti 🚕"

BOT_TOKEN = os.getenv(
    "BOT_TOKEN", ""
).strip()

ADMIN_ID = int(os.getenv("ADMIN_ID", "2021589980"))

CARD_NUMBER = "4073 4200 1546 5473"
CARD_HOLDER = "R.K"
MOD_PRICE = "5 000 so‘m"

# Barcha o'yin modlari (Taksi Toshkent + yangi qo'shilganlar)
GAME_MODS: dict[str, str] = {
    "Taksi Toshkent": "https://5mod.ru/igry/arkady/39466-taxi-tashkent-car-simulator-140-mod-money.html",
    "Stick War Legacy": "https://happymod.cloud/download-stick-war-legacy-mod-unlimited-gems-2026-1-483-mod/com.maxgames.stickwarlegacy/",
    "Axes in Motion Racing": "https://happymod.cloud/axesinmotion-racing-mod-apk-7-8-5-mod/com.aim.racing/",
    "Roblox": "https://happymod.cloud/roblox-mod-apk-2-701-966-v2-702-613-mod/com.roblox.client/",
    "Brawl Stars": "https://happymod.cloud/brawl-stars-mod-apk-64-226-unlimited-money-mod/com.supercell.brawlstars/",
    "Subway Surfers": "https://happymod.cloud/subway-surfers-3-59-2-mod-menu-mod/com.kiloo.subwaysurf/",
    "Minecraft": "https://happymod.cloud/download-minecraft-mod-menu-1-26-10-26-mod/com.mojang.minecraftpe/",
    "Truckers of Europe 3": "https://happymod.cloud/download-truckers-of-europe-3-mod-unlimited-money-0-49-9-mod/com.WandaSoftware.TruckersofEurope3/",
    "GTA San Andreas": "https://happymod.cloud/download-grand-theft-auto-san-andreas-mod-unlimited-money-2-11-277-mod/com.rockstargames.gtasa/",
}

CHANNEL_URL = "https://t.me/taksi_toshkent_n1"
CHAT_URL = "https://t.me/+B_ertA8edFkwOTcy"
CONTACT_HANDLE = "@taksi_toshkent_n1"
ADMIN_HANDLE = "@OtabekWeb"

START_STICKER_ID = ""
ORDER_STICKER_ID = ""
QUESTION_STICKER_ID = ""

MENU_BUTTONS = [
    "🎮 O‘yin modlari (5 ming)",
    "💳 To‘lov rekvizitlari",
    "❓ Savol berish",
    "🏆 Kanal va hurmat",
    "🤝 Do‘st taklif qilish",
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
    "To‘lov amalga oshirilgach, chek (rasm yoki skrinshot) ni shu yerga yuboring 👇"
)

BUY_ACCEPTED_VARIANTS = [
    (
        "✅ <b>To‘lov cheki qabul qilindi!</b>\n\n"
        f"Tekshiruvdan so‘ng mod havolasi <b>{ADMIN_HANDLE}</b> orqali shu yerga yuboriladi 🙏"
    ),
    (
        "🧾 <b>Arizangiz ro‘yxatga olindi!</b>\n\n"
        f"Chek ko‘rib chiqilgach, <b>{ADMIN_HANDLE}</b> sizga havolani yuboradi."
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

# Admin xabariga Reply qilinganda qaysi foydalanuvchiga javob yuborishni saqlash
REPLY_TARGET_USERS: dict[int, int] = {}
MAX_REPLY_MAP_SIZE = 5000

# --- BAZA (REFERAL + CHEK XESHLARI) ---
REFERRAL_DB_PATH = os.getenv("REFERRAL_DB_PATH", "referrals.sqlite3")


def init_db() -> None:
    with sqlite3.connect(REFERRAL_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS referral_users (
                user_id INTEGER PRIMARY KEY,
                invited_by INTEGER,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL,
                joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS receipt_hashes (
                file_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                game_name TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def check_and_save_receipt_hash(
    file_hash: str, user_id: int, game_name: str
) -> tuple[bool, str]:
    """Chek rasmi avval yuborilganini tekshiradi.
    Agar yangi bo'lsa saqlaydi va (False, "") qaytaradi.
    Agar avval yuborilgan bo'lsa (True, eski_ma'lumot) qaytaradi.
    """
    with sqlite3.connect(REFERRAL_DB_PATH) as conn:
        row = conn.execute(
            "SELECT user_id, game_name, created_at FROM receipt_hashes WHERE file_hash = ?",
            (file_hash,),
        ).fetchone()
        if row:
            old_uid, old_game, old_time = row
            return True, f"ID: <code>{old_uid}</code> | O‘yin: <b>{html.escape(old_game)}</b> | Vaqt: {old_time}"
        conn.execute(
            "INSERT INTO receipt_hashes (file_hash, user_id, game_name) VALUES (?, ?, ?)",
            (file_hash, user_id, game_name),
        )
        conn.commit()
        return False, ""


def register_referral(user: Any, referrer_id: int | None) -> bool:
    """Yangi foydalanuvchini bir marta yozadi; o‘zini taklif qilish hisoblanmaydi."""
    if not user or user.is_bot:
        return False
    inviter = referrer_id if referrer_id and referrer_id != user.id else None
    with sqlite3.connect(REFERRAL_DB_PATH) as conn:
        exists = conn.execute(
            "SELECT 1 FROM referral_users WHERE user_id = ?", (user.id,)
        ).fetchone()
        if exists:
            return False
        conn.execute(
            "INSERT INTO referral_users (user_id, invited_by, full_name, username) VALUES (?, ?, ?, ?)",
            (user.id, inviter, user.full_name or "Foydalanuvchi", user.username or ""),
        )
        conn.commit()
        return inviter is not None


def referral_count(user_id: int) -> int:
    with sqlite3.connect(REFERRAL_DB_PATH) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM referral_users WHERE invited_by = ?", (user_id,)
        ).fetchone()
    return int(row[0] if row else 0)


init_db()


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
            [KeyboardButton(text=MENU_BUTTONS[3]), KeyboardButton(text=MENU_BUTTONS[4])],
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


def admin_receipt_keyboard(user_id: int, game_index: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Tasdiqlash (Mod berish)",
                    callback_data=f"pay_ok:{user_id}:{game_index}",
                ),
                InlineKeyboardButton(
                    text="❌ Rad etish (Soxta)",
                    callback_data=f"pay_no:{user_id}:{game_index}",
                ),
            ]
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
    bot: Bot,
    source_message: Message,
    notice_html: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Adminga xabar yuboradi va Reply ishlashi uchun message_id -> user_id ni bog'laydi."""
    if not source_message.from_user or source_message.from_user.id == ADMIN_ID:
        return

    sent = await bot.send_message(
        chat_id=ADMIN_ID, text=notice_html, reply_markup=reply_markup
    )
    remember_reply_target(sent.message_id, source_message.from_user.id)

    if not source_message.text:
        forwarded = await source_message.forward(chat_id=ADMIN_ID)
        remember_reply_target(forwarded.message_id, source_message.from_user.id)


async def send_admin_reply_payload(
    bot: Bot, target_user_id: int, reply_msg: Message
) -> bool:
    """Adminning Reply xabarini foydalanuvchiga matn, rasm yoki fayl ko'rinishida yuboradi."""
    header = "📩 <b>Admin javobi:</b>"
    if reply_msg.text:
        safe_text = html.escape(reply_msg.text)
        await bot.send_message(chat_id=target_user_id, text=f"{header}\n\n{safe_text}")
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


class AdminActivityMiddleware(BaseMiddleware):
    """Foydalanuvchi faolligi va bot javobini qisqa jurnal ko'rinishida adminga yuboradi."""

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
                formatted_replies = "\n---\n".join(html.escape(r) for r in bot_replies)
                bot_said_block = f"🤖 <b>Bot javobi:</b>\n{formatted_replies}"
            else:
                bot_said_block = "🤖 <b>Bot javobi:</b> <i>(qo‘shimcha matn yo‘q)</i>"

            log_text = (
                "👁 <b>Faollik jurnali</b>\n"
                f"{user_info_text(event)}\n\n"
                f"💬 <b>Foydalanuvchi:</b>\n{user_said}\n\n"
                f"{bot_said_block}\n\n"
                "<i>Javob yozish uchun ushbu xabarga Reply qiling.</i>"
            )
            if len(log_text) > 4000:
                log_text = log_text[:3990] + "\n..."

            sent_log = await original_send_message(chat_id=ADMIN_ID, text=log_text)
            if event.from_user:
                remember_reply_target(sent_log.message_id, event.from_user.id)

            if not event.text:
                forwarded = await event.forward(chat_id=ADMIN_ID)
                if event.from_user:
                    remember_reply_target(forwarded.message_id, event.from_user.id)


dp = Dispatcher()
dp.message.outer_middleware(AdminActivityMiddleware())


# --- FAQAT ADMIN (ADMIN_ID) BUYRUQLARI, TUGMALARI VA REPLY JAVOBLARI ---
@dp.message(F.from_user.id == ADMIN_ID, Command("mod"))
async def admin_get_mod_link(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        available = "\n".join(f"• <code>{name}</code>" for name in GAME_MODS)
        await message.answer(
            "🔗 <b>Mod havolasini olish:</b>\n"
            "Foydalanish: <code>/mod O'yin nomi</code>\n\n"
            f"Mavjud o‘yinlar:\n{available}"
        )
        return

    query = parts[1].strip().lower()
    matched = next(
        ((name, url) for name, url in GAME_MODS.items() if query in name.lower()),
        None,
    )
    if not matched:
        await message.answer(
            "⚠️ Bunday nomli o‘yin topilmadi. <code>/mod</code> deb yozib ro‘yxatni ko‘ring."
        )
        return

    game_name, mod_url = matched
    await message.answer(
        f"🎮 <b>{html.escape(game_name)}</b>\n"
        f"🔗 Havola: {html.escape(mod_url)}"
    )


@dp.callback_query(F.from_user.id == ADMIN_ID, F.data.startswith(("pay_ok:", "pay_no:")))
async def admin_handle_receipt_decision(call: CallbackQuery, bot: Bot) -> None:
    parts = (call.data or "").split(":")
    if len(parts) != 3:
        await call.answer("Xato ma'lumot", show_alert=True)
        return

    action, user_id_str, game_idx_str = parts
    try:
        target_user_id = int(user_id_str)
        game_idx = int(game_idx_str)
        game_name = GAME_BUTTONS[game_idx]
        mod_url = GAME_MODS[game_name]
    except (ValueError, IndexError):
        await call.answer("O‘yin yoki foydalanuvchi topilmadi", show_alert=True)
        return

    try:
        if action == "pay_ok":
            await bot.send_message(
                chat_id=target_user_id,
                text=(
                    f"✅ <b>To‘lovingiz tasdiqlandi!</b>\n\n"
                    f"🎮 O‘yin: <b>{html.escape(game_name)}</b>\n"
                    f"🔗 Mod havolasi:\n{html.escape(mod_url)}\n\n"
                    "Yaxshi o‘yin tilaymiz! 🚕"
                ),
            )
            status_text = "✅ <b>HOLAT: TASDIQLANDI (Mod yuborildi)</b>"
            await call.answer("Tasdiqlandi va mod yuborildi!")
        else:
            await bot.send_message(
                chat_id=target_user_id,
                text=(
                    "❌ <b>To‘lov chekingiz rad etildi!</b>\n\n"
                    "Yuborilgan chek soxta, noto‘g‘ri yoki avval ishlatilgan bo‘lishi mumkin.\n"
                    f"Savol bo‘lsa adminga murojaat qiling: {ADMIN_HANDLE}"
                ),
            )
            status_text = "❌ <b>HOLAT: RAD ETILDI (Soxta/Noto‘g‘ri)</b>"
            await call.answer("Rad etildi!")

        if call.message and isinstance(call.message, Message):
            old_text = call.message.html_text or ""
            await call.message.edit_text(
                text=f"{old_text}\n\n{status_text}",
                reply_markup=None,
            )
    except Exception as exc:
        await call.answer(f"Xatolik: {exc}", show_alert=True)


@dp.message(F.from_user.id == ADMIN_ID, F.reply_to_message)
async def admin_reply_to_user(message: Message, bot: Bot) -> None:
    if not message.reply_to_message:
        return

    target_user_id = REPLY_TARGET_USERS.get(message.reply_to_message.message_id)
    if not target_user_id:
        await message.answer(
            "⚠️ <b>Javob yuborib bo‘lmadi:</b> ushbu xabar egasi topilmadi "
            "(bot qayta ishga tushgan bo‘lishi mumkin)."
        )
        return

    try:
        sent_ok = await send_admin_reply_payload(bot, target_user_id, message)
        if not sent_ok:
            await message.answer(
                "⚠️ Javobni matn, rasm yoki fayl ko‘rinishida yuboring."
            )
            return
        await message.answer("✅ <b>Javobingiz foydalanuvchiga yuborildi.</b>")
    except Exception as exc:
        await message.answer(
            f"❌ <b>Yuborishda xatolik:</b> <code>{html.escape(str(exc))}</code>"
        )


# --- FOYDALANUVCHI OQIMI ---
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    if message.from_user:
        parts = (message.text or "").split(maxsplit=1)
        referrer_id = None
        if len(parts) > 1 and parts[1].startswith("ref_"):
            try:
                referrer_id = int(parts[1][4:])
            except ValueError:
                referrer_id = None
        register_referral(message.from_user, referrer_id)
    await send_sticker_safe(message, START_STICKER_ID)
    if message.from_user and message.from_user.id == ADMIN_ID:
        await message.answer(
            f"{WELCOME_TEXT}\n\n"
            "🛠 <b>Admin rejimi faol:</b> foydalanuvchi xabariga <b>Reply</b> qilib javob "
            "bering yoki <code>/mod</code> buyrug‘idan foydalaning.",
            reply_markup=main_menu(),
        )
        return
    await message.answer(WELCOME_TEXT, reply_markup=main_menu())


@dp.message(F.text == CANCEL_BUTTON)
async def cancel_action(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(CANCELLED_TEXT, reply_markup=main_menu())


@dp.message(F.text == MENU_BUTTONS[0])
async def show_games(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(GAMES_MENU_TEXT, reply_markup=games_menu())


@dp.message(F.text.in_(GAME_BUTTONS))
async def select_game(message: Message, state: FSMContext) -> None:
    game_name = message.text or ""
    await state.update_data(selected_game=game_name)
    await state.set_state(UserFlow.waiting_payment)
    await message.answer(
        GAME_SELECTED_TEXT.format(game_name=html.escape(game_name)),
        reply_markup=cancel_menu(),
    )


@dp.message(UserFlow.waiting_payment, ~F.text.in_(ALL_NAV_BUTTONS))
async def buy_mod_finish(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    raw_game = str(data.get("selected_game") or GAME_BUTTONS[0])
    selected_game = html.escape(raw_game)
    game_index = GAME_BUTTONS.index(raw_game) if raw_game in GAME_BUTTONS else 0
    await state.clear()

    # --- CHEKNI BEPUL TEKSHIRISH (SHA-256 XESH) ---
    check_status = "🟡 <b>Chek holati:</b> Rasm yuborilmagan (faqat matn/izoh) — qo‘lda tekshiring!"
    user_id = message.from_user.id if message.from_user else 0

    file_id_to_check = None
    if message.photo:
        file_id_to_check = message.photo[-1].file_id
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        file_id_to_check = message.document.file_id

    if file_id_to_check:
        try:
            tg_file = await bot.get_file(file_id_to_check)
            if tg_file.file_path:
                buf = io.BytesIO()
                await bot.download_file(tg_file.file_path, destination=buf)
                file_hash = hashlib.sha256(buf.getvalue()).hexdigest()
                is_dup, dup_info = check_and_save_receipt_hash(
                    file_hash, user_id, raw_game
                )
                if is_dup:
                    check_status = (
                        "🚨 <b>SHUBHALI / TAKRORIY CHEK!</b>\n"
                        f"Ushbu rasm avval ham yuborilgan:\n{dup_info}"
                    )
                else:
                    check_status = (
                        "🟢 <b>Tekshiruv:</b> Yangi rasm (avval yuborilmagan). "
                        "Baribir kartangizga pul tushganini tekshirib tasdiqlang."
                    )
        except Exception as exc:
            check_status = f"⚠️ <b>Rasmni tekshirishda xato:</b> {html.escape(str(exc))}"

    payment_notice = (
        "💳 <b>Yangi to‘lov arizasi</b>\n"
        f"{user_info_text(message)}\n"
        f"🎮 Tanlangan o‘yin: <b>{selected_game}</b>\n"
        f"📝 Ma'lumot: {describe_user_input(message)}\n\n"
        f"{check_status}\n\n"
        "<i>Javob berish uchun tugmalardan foydalaning yoki Reply qiling.</i>"
    )
    markup = admin_receipt_keyboard(user_id, game_index) if user_id else None
    await notify_admin_with_reply_map(bot, message, payment_notice, reply_markup=markup)

    await send_sticker_safe(message, ORDER_STICKER_ID)
    await message.answer(random.choice(BUY_ACCEPTED_VARIANTS), reply_markup=main_menu())


@dp.message(F.text == MENU_BUTTONS[1])
async def show_card(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(CARD_INFO_TEXT, reply_markup=main_menu())


@dp.message(F.text == MENU_BUTTONS[2])
async def ask_question(message: Message, state: FSMContext) -> None:
    await state.set_state(UserFlow.waiting_question)
    await message.answer(QUESTION_PROMPT_TEXT, reply_markup=cancel_menu())


@dp.message(UserFlow.waiting_question, ~F.text.in_(ALL_NAV_BUTTONS))
async def receive_question(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()

    question_notice = (
        "❓ <b>Yangi savol</b>\n"
        f"{user_info_text(message)}\n\n"
        f"💬 <b>Matn:</b>\n{describe_user_input(message)}\n\n"
        "<i>Javob berish uchun ushbu xabarga Reply qiling.</i>"
    )
    await notify_admin_with_reply_map(bot, message, question_notice)

    await send_sticker_safe(message, QUESTION_STICKER_ID)
    await message.answer(
        random.choice(QUESTION_ACCEPTED_VARIANTS), reply_markup=main_menu()
    )


@dp.message(F.text == MENU_BUTTONS[4])
async def show_referral(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    if not message.from_user:
        return
    me = await bot.get_me()
    if not me.username:
        await message.answer("⚠️ Bot username topilmadi. Admin bilan bog‘laning.")
        return
    link = f"https://t.me/{me.username}?start=ref_{message.from_user.id}"
    invited = referral_count(message.from_user.id)
    safe_name = html.escape(message.from_user.full_name or "do‘stlar")
    text = (
        "🤝 <b>DO‘STLARINGIZNI TAKLIF QILING!</b>\n\n"
        f"Salom, <b>{safe_name}</b>! Botimizni do‘stlaringizga yuboring.\n\n"
        "1) Quyidagi maxsus havolani do‘stlaringizga yuboring.\n"
        "2) Do‘stingiz havola orqali botga birinchi marta kirsa, taklifingiz hisoblanadi.\n"
        "3) Har bir yangi taklif qilingan do‘st hisobingizga qo‘shiladi.\n\n"
        f"👥 <b>Siz taklif qilgan do‘stlar: {invited} ta</b>\n\n"
        "🔗 <b>Sizning taklif havolangiz:</b>\n"
        f"<code>{html.escape(link)}</code>\n\n"
        "🚕 Do‘stlaringizni taklif qiling va Taksi Toshkent hamjamiyatini kengaytiring!"
    )
    share_text = quote("Taksi Toshkent botiga qo‘shiling!")
    share_url = f"https://t.me/share/url?url={quote(link, safe='')}&text={share_text}"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📨 Do‘stga yuborish", url=share_url)],
            [InlineKeyboardButton(text="📢 Kanalga o‘tish", url=CHANNEL_URL)],
        ]
    )
    await message.answer(text, reply_markup=keyboard)


@dp.message(F.text == MENU_BUTTONS[3])
async def show_respect(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(RESPECT_TEXT, reply_markup=community_keyboard())


# --- RENDER WEB SERVICE UCHUN HTTP PORT SERVERI ---
async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="Taksi Toshkent Mod Boti ishlamoqda")


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    return runner


async def main() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    runner = await start_web_server()
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
