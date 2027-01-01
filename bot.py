
import asyncio
import hashlib
import html
import logging
import os
import random
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict
from urllib.parse import quote

from dotenv import load_dotenv
from aiohttp import web
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup, TelegramObject
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
load_dotenv()

def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default

@dataclass(frozen=True)
class Config:
    bot_token: str = os.getenv("BOT_TOKEN", "").strip()
    admin_id: int = _int_env("ADMIN_ID", 2021589980)
    db_path: str = os.getenv("DB_PATH", "modstore.sqlite3")
    legacy_db_path: str = os.getenv("LEGACY_DB_PATH", "referrals.sqlite3")
    card_number: str = os.getenv("CARD_NUMBER", "4073 4200 1546 5473")
    card_holder: str = os.getenv("CARD_HOLDER", "R.K")
    default_price: int = _int_env("DEFAULT_PRICE", 5000)
    channel_url: str = os.getenv("CHANNEL_URL", "https://t.me/taksi_toshkent_n1")
    chat_url: str = os.getenv("CHAT_URL", "https://t.me/+B_ertA8edFkwOTcy")
    admin_handle: str = os.getenv("ADMIN_HANDLE", "@OtabekWeb")
    support_handle: str = os.getenv("SUPPORT_HANDLE", "@OtabekWeb")
    port: int = _int_env("PORT", 8080)
    click_merchant_id: str = os.getenv("CLICK_MERCHANT_ID", "")
    click_service_id: str = os.getenv("CLICK_SERVICE_ID", "")
    click_secret_key: str = os.getenv("CLICK_SECRET_KEY", "")
    payme_merchant_id: str = os.getenv("PAYME_MERCHANT_ID", "")
    payme_key: str = os.getenv("PAYME_KEY", "")
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")

config = Config()


# ==================== DATABASE ====================

LEGACY_GAMES = {
    "Taksi Toshkent": ("https://5mod.ru/igry/arkady/39466-taxi-tashkent-car-simulator-140-mod-money.html", "Simulator"),
    "Stick War Legacy": ("https://happymod.cloud/download-stick-war-legacy-mod-unlimited-gems-2026-1-483-mod/com.maxgames.stickwarlegacy/", "Strategy"),
    "Axes in Motion Racing": ("https://happymod.cloud/axesinmotion-racing-mod-apk-7-8-5-mod/com.aim.racing/", "Racing"),
    "Roblox": ("https://happymod.cloud/roblox-mod-apk-2-701-966-v2-702-613-mod/com.roblox.client/", "Other Games"),
    "Brawl Stars": ("https://happymod.cloud/brawl-stars-mod-apk-64-226-unlimited-money-mod/com.supercell.brawlstars/", "Action"),
    "Subway Surfers": ("https://happymod.cloud/subway-surfers-3-59-2-mod-menu-mod/com.kiloo.subwaysurf/", "Arcade"),
    "Minecraft": ("https://happymod.cloud/download-minecraft-mod-menu-1-26-10-26-mod/com.mojang.minecraftpe/", "Other Games"),
    "Truckers of Europe 3": ("https://happymod.cloud/download-truckers-of-europe-3-mod-unlimited-money-0-49-9-mod/com.WandaSoftware.TruckersofEurope3/", "Simulator"),
    "GTA San Andreas": ("https://happymod.cloud/download-grand-theft-auto-san-andreas-mod-unlimited-money-2-11-277-mod/com.rockstargames.gtasa/", "Action"),
}
CATEGORIES = ["Simulator", "Racing", "Action", "Strategy", "Arcade", "Other Games"]

@contextmanager
def db():
    conn = sqlite3.connect(config.db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, username TEXT DEFAULT '', joined_at TEXT DEFAULT CURRENT_TIMESTAMP, balance INTEGER NOT NULL DEFAULT 0, is_blocked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL DEFAULT 'Other Games', description TEXT DEFAULT '', mod_features TEXT DEFAULT '', version TEXT DEFAULT '', file_size TEXT DEFAULT '', price INTEGER NOT NULL DEFAULT 5000, image_file_id TEXT DEFAULT '', mod_url TEXT NOT NULL, visible INTEGER NOT NULL DEFAULT 1, sales INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, order_code TEXT UNIQUE NOT NULL, user_id INTEGER NOT NULL, game_id INTEGER NOT NULL, amount INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', payment_method TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(user_id), FOREIGN KEY(game_id) REFERENCES games(id));
        CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, user_id INTEGER NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', receipt_file_id TEXT DEFAULT '', receipt_hash TEXT DEFAULT '', provider_payment_id TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(order_id) REFERENCES orders(id));
        CREATE TABLE IF NOT EXISTS balances(user_id INTEGER PRIMARY KEY, amount INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(user_id));
        CREATE TABLE IF NOT EXISTS balance_transactions(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, amount INTEGER NOT NULL, kind TEXT NOT NULL, note TEXT DEFAULT '', admin_id INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS referrals(user_id INTEGER PRIMARY KEY, invited_by INTEGER, full_name TEXT NOT NULL, username TEXT DEFAULT '', joined_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS receipt_hashes(file_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, game_name TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS blocked_users(user_id INTEGER PRIMARY KEY, reason TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS admin_logs(id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, action TEXT NOT NULL, details TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
        CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
        CREATE INDEX IF NOT EXISTS idx_payments_hash ON payments(receipt_hash);
        """)
        for cat in CATEGORIES:
            c.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (cat,))
        for name, (url, cat) in LEGACY_GAMES.items():
            c.execute("INSERT OR IGNORE INTO games(name,category,description,mod_features,price,mod_url) VALUES(?,?,?,?,?,?)",
                      (name, cat, f"{name} uchun MOD versiya.", "MOD imkoniyatlari manba sahifasida ko‘rsatilgan.", config.default_price, url))
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('card_number',?)", (config.card_number,))
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('card_holder',?)", (config.card_holder,))
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('channel_url',?)", (config.channel_url,))
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('support_handle',?)", (config.support_handle,))
        c.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES(1)")
    migrate_legacy()

def migrate_legacy():
    path = Path(config.legacy_db_path)
    if not path.exists() or str(path.resolve()) == str(Path(config.db_path).resolve()):
        return
    try:
        old = sqlite3.connect(str(path))
        old.row_factory = sqlite3.Row
        with db() as new:
            tables = {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "referral_users" in tables:
                for r in old.execute("SELECT user_id,invited_by,full_name,username,joined_at FROM referral_users"):
                    new.execute("INSERT OR IGNORE INTO referrals(user_id,invited_by,full_name,username,joined_at) VALUES(?,?,?,?,?)",
                                tuple(r))
                    new.execute("INSERT OR IGNORE INTO users(user_id,full_name,username) VALUES(?,?,?)",
                                (r["user_id"], r["full_name"], r["username"]))
            if "receipt_hashes" in tables:
                for r in old.execute("SELECT file_hash,user_id,game_name,created_at FROM receipt_hashes"):
                    new.execute("INSERT OR IGNORE INTO receipt_hashes(file_hash,user_id,game_name,created_at) VALUES(?,?,?,?)", tuple(r))
        old.close()
    except sqlite3.Error:
        # Keep the legacy database untouched; migration can be retried after fixing access/schema.
        return

def register_user(user, referrer_id=None):
    if not user or user.is_bot:
        return False
    inviter = referrer_id if referrer_id and referrer_id != user.id else None
    with db() as c:
        c.execute("INSERT OR IGNORE INTO users(user_id,full_name,username) VALUES(?,?,?)",
                  (user.id, user.full_name or "Foydalanuvchi", user.username or ""))
        row = c.execute("SELECT 1 FROM referrals WHERE user_id=?", (user.id,)).fetchone()
        if row:
            return False
        c.execute("INSERT INTO referrals(user_id,invited_by,full_name,username) VALUES(?,?,?,?)",
                  (user.id, inviter, user.full_name or "Foydalanuvchi", user.username or ""))
        return inviter is not None

def get_setting(key, default=""):
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

def set_setting(key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

def get_game(game_id):
    with db() as c:
        return c.execute("SELECT * FROM games WHERE id=? AND visible=1", (game_id,)).fetchone()

def get_games(category=None, search=None, order="created_at DESC", limit=8, offset=0):
    allowed = {"created_at DESC", "sales DESC", "price ASC", "price DESC"}
    order = order if order in allowed else "created_at DESC"
    sql = "SELECT * FROM games WHERE visible=1"
    args = []
    if category:
        sql += " AND category=?"; args.append(category)
    if search:
        sql += " AND name LIKE ?"; args.append(f"%{search}%")
    sql += f" ORDER BY {order} LIMIT ? OFFSET ?"
    args += [limit, offset]
    with db() as c:
        return c.execute(sql, args).fetchall()

def create_order(user_id, game_id):
    import secrets
    with db() as c:
        game = c.execute("SELECT * FROM games WHERE id=? AND visible=1", (game_id,)).fetchone()
        if not game: raise ValueError("O‘yin topilmadi.")
        code = "MG" + secrets.token_hex(4).upper()
        cur = c.execute("INSERT INTO orders(order_code,user_id,game_id,amount) VALUES(?,?,?,?)",
                        (code, user_id, game_id, game["price"]))
        return cur.lastrowid, code, game["price"]

def get_order(order_id):
    with db() as c:
        return c.execute("SELECT o.*,g.name game_name,g.mod_url FROM orders o JOIN games g ON g.id=o.game_id WHERE o.id=?", (order_id,)).fetchone()

def create_payment(order_id, user_id, amount, method, file_id="", file_hash=""):
    with db() as c:
        if file_hash and c.execute("SELECT 1 FROM receipt_hashes WHERE file_hash=?", (file_hash,)).fetchone():
            raise ValueError("Bu chek avval yuborilgan.")
        cur = c.execute("INSERT INTO payments(order_id,user_id,amount,method,receipt_file_id,receipt_hash) VALUES(?,?,?,?,?,?)",
                        (order_id,user_id,amount,method,file_id,file_hash))
        if file_hash:
            order = c.execute("SELECT g.name FROM orders o JOIN games g ON g.id=o.game_id WHERE o.id=?", (order_id,)).fetchone()
            c.execute("INSERT INTO receipt_hashes(file_hash,user_id,game_name) VALUES(?,?,?)", (file_hash,user_id,order["name"] if order else "Balans"))
        c.execute("UPDATE orders SET status='review',payment_method=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (method,order_id))
        return cur.lastrowid

def decide_order(order_id, approved, admin_id):
    with db() as c:
        row = c.execute("SELECT o.*,g.mod_url,g.name game_name FROM orders o JOIN games g ON g.id=o.game_id WHERE o.id=?", (order_id,)).fetchone()
        if not row or row["status"] not in ("pending","review"): return None
        status = "paid" if approved else "rejected"
        c.execute("UPDATE orders SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status,order_id))
        c.execute("UPDATE payments SET status=? WHERE order_id=? AND status='pending'", (status,order_id))
        if approved: c.execute("UPDATE games SET sales=sales+1 WHERE id=?", (row["game_id"],))
        c.execute("INSERT INTO admin_logs(admin_id,action,details) VALUES(?,?,?)", (admin_id,"order_decision",f"{row['order_code']}:{status}"))
        return dict(row)

def mark_order_done(order_id):
    with db() as c:
        c.execute("UPDATE orders SET status='done',updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='paid'", (order_id,))

def add_balance(user_id, amount, kind, note="", admin_id=0):
    if amount <= 0: raise ValueError("Summa musbat bo‘lishi kerak.")
    with db() as c:
        c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amount,user_id))
        if c.total_changes == 0: raise ValueError("Foydalanuvchi topilmadi.")
        c.execute("INSERT INTO balances(user_id,amount) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET amount=amount+excluded.amount,updated_at=CURRENT_TIMESTAMP", (user_id,amount))
        c.execute("INSERT INTO balance_transactions(user_id,amount,kind,note,admin_id) VALUES(?,?,?,?,?)", (user_id,amount,kind,note,admin_id))

def buy_with_balance(user_id, game_id):
    with db() as c:
        game = c.execute("SELECT * FROM games WHERE id=? AND visible=1", (game_id,)).fetchone()
        user = c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not game or not user: raise ValueError("Ma’lumot topilmadi.")
        if user["balance"] < game["price"]: raise ValueError("Balans yetarli emas.")
        c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (game["price"],user_id))
        c.execute("INSERT INTO balance_transactions(user_id,amount,kind,note) VALUES(?,?,?,?)", (user_id,-game["price"],"purchase",game["name"]))
        code = "MG" + __import__("secrets").token_hex(4).upper()
        cur = c.execute("INSERT INTO orders(order_code,user_id,game_id,amount,status,payment_method) VALUES(?,?,?,?,?,?)",
                        (code,user_id,game_id,game["price"],"done","balance"))
        c.execute("UPDATE games SET sales=sales+1 WHERE id=?", (game_id,))
        return dict(game), code

def profile(user_id):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

def referral_total(user_id):
    with db() as c:
        return c.execute("SELECT COUNT(*) n FROM referrals WHERE invited_by=?", (user_id,)).fetchone()["n"]

def user_orders(user_id, limit=10):
    with db() as c:
        return c.execute("SELECT o.*,g.name game_name FROM orders o JOIN games g ON g.id=o.game_id WHERE user_id=? ORDER BY o.id DESC LIMIT ?", (user_id,limit)).fetchall()

def admin_stats():
    with db() as c:
        return dict(c.execute("""SELECT
        (SELECT COUNT(*) FROM users) users,
        (SELECT COUNT(*) FROM users WHERE date(joined_at)=date('now')) today_users,
        (SELECT COUNT(*) FROM orders) orders,
        (SELECT COUNT(*) FROM orders WHERE date(created_at)=date('now')) today_orders,
        (SELECT COALESCE(SUM(amount),0) FROM orders WHERE status IN ('paid','done')) revenue,
        (SELECT COUNT(*) FROM orders WHERE status IN ('pending','review')) pending""").fetchone())

def admin_games():
    with db() as c:
        return c.execute("SELECT * FROM games ORDER BY id DESC").fetchall()

def set_game_price(game_id, price):
    with db() as c: c.execute("UPDATE games SET price=? WHERE id=?", (price,game_id))

def add_game(name, category, price, url, description="", mod_features=""):
    with db() as c:
        c.execute(
            "INSERT INTO games(name,category,price,mod_url,description,mod_features) VALUES(?,?,?,?,?,?)",
            (name, category, price, url, description, mod_features)
        )


def update_game_field(game_id, field, value):
    allowed = {"name", "category", "price", "mod_url", "description", "mod_features"}
    if field not in allowed:
        raise ValueError("Noto‘g‘ri maydon.")
    with db() as c:
        c.execute(f"UPDATE games SET {field}=? WHERE id=?", (value, game_id))
        if c.total_changes == 0:
            raise ValueError("O‘yin topilmadi.")


def delete_game(game_id):
    with db() as c:
        row = c.execute("SELECT name FROM games WHERE id=?", (game_id,)).fetchone()
        if not row:
            return None
        # Orders reference games; hide instead of hard-delete if purchase history exists.
        used = c.execute("SELECT 1 FROM orders WHERE game_id=? LIMIT 1", (game_id,)).fetchone()
        if used:
            c.execute("UPDATE games SET visible=0 WHERE id=?", (game_id,))
        else:
            c.execute("DELETE FROM games WHERE id=?", (game_id,))
        return row["name"]

def log_admin(admin_id, action, details=""):
    with db() as c: c.execute("INSERT INTO admin_logs(admin_id,action,details) VALUES(?,?,?)", (admin_id,action,details))

# ==================== KEYBOARDS ====================

def main_menu(show_admin=False):
    # Doimiy va ixcham menyu: muhim tugmalar pastda yashirinib qolmaydi.
    rows = [
        [KeyboardButton(text="🎮 MOD DO‘KONI")],
        [
            KeyboardButton(text="🔎 QIDIRUV"),
            KeyboardButton(text="👤 PROFILIM"),
        ],
        [
            KeyboardButton(text="💳 BALANSIM"),
            KeyboardButton(text="📦 BUYURTMALARIM"),
        ],
        [
            KeyboardButton(text="🤝 DO‘ST TAKLIF QILISH"),
            KeyboardButton(text="💬 YORDAM"),
        ],
        [KeyboardButton(text="📢 TELEGRAM KANAL")],
    ]
    if show_admin:
        rows.append([KeyboardButton(text="🛠 ADMIN PANEL")])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        is_persistent=True,
        one_time_keyboard=False,
        input_field_placeholder="Bo‘limni tanlang..."
    )

def categories_kb(categories):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎮 {c}", callback_data=f"cat:{c}")] for c in categories
    ] + [[InlineKeyboardButton(text="🆕 Barcha o‘yinlar", callback_data="cat:all")]])

def games_kb(games, page=0):
    rows = [[InlineKeyboardButton(text=f"{g['name']} — {g['price']:,} so‘m", callback_data=f"game:{g['id']}")] for g in games]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"page:{page-1}"))
    if len(games) >= 8:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"page:{page+1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)

def game_detail_kb(game_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Buyurtma berish", callback_data=f"buy:{game_id}")],
        [InlineKeyboardButton(text="⬅️ Do‘konga qaytish", callback_data="shop:categories")]
    ])

def payment_kb(order_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Uzcard / Humo", callback_data=f"method:card:{order_id}")],
        [InlineKeyboardButton(text="🟦 Click (manual)", callback_data=f"method:click:{order_id}")],
        [InlineKeyboardButton(text="🟩 Payme (manual)", callback_data=f"method:payme:{order_id}")],
        [InlineKeyboardButton(text="💰 Balansdan to‘lash", callback_data=f"balancebuy:{order_id}")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"cancel:{order_id}")]
    ])

def admin_order_kb(order_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"admin:ok:{order_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"admin:no:{order_id}")
    ]])

# ==================== HANDLERS ====================

# ==================== START HANDLERS ====================

router_start = Router()

@router_start.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    ref = None
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try: ref = int(parts[1][4:])
        except ValueError: pass
    register_user(message.from_user, ref)
    await message.answer(
        "🚕 <b>Taksi Toshkent MOD STORE</b>\nKerakli o‘yinni tanlang.",
        reply_markup=main_menu(show_admin=is_admin(message.from_user.id))
    )


# ==================== SHOP HANDLERS ====================

router_shop = Router()
class SearchFlow(StatesGroup):
    query = State()

@router_shop.message(F.text == "🎮 MOD DO‘KONI")
async def shop(message: Message):
    games = get_games(limit=8, offset=0)
    if not games:
        await message.answer("Hozircha o‘yinlar yo‘q.", reply_markup=main_menu())
        return
    await message.answer("🎮 <b>Barcha o‘yinlar</b>", reply_markup=games_kb(games, 0))


@router_shop.callback_query(F.data.startswith("page:"))
async def page(call: CallbackQuery):
    try: p = max(0, min(1000, int(call.data.split(":")[1])))
    except ValueError: p = 0
    games = get_games(limit=8, offset=p*8)
    await call.message.edit_text("🎮 <b>O‘yinlar</b>", reply_markup=games_kb(games,p))
    await call.answer()

@router_shop.callback_query(F.data.startswith("game:"))
async def game_detail(call: CallbackQuery):
    try: game_id = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("Noto‘g‘ri o‘yin", show_alert=True); return
    g = get_game(game_id)
    if not g:
        await call.answer("O‘yin topilmadi", show_alert=True); return
    text = (f"🎮 <b>{html.escape(g['name'])}</b>\n"
            f"📂 Kategoriya: {html.escape(g['category'])}\n"
            f"📝 {html.escape(g['description'] or 'Tavsif mavjud emas')}\n"
            f"✨ MOD: {html.escape(g['mod_features'] or 'Ma’lumot mavjud emas')}\n"
            f"🔖 Versiya: {html.escape(g['version'] or 'Ko‘rsatilmagan')}\n"
            f"📦 Hajmi: {html.escape(g['file_size'] or 'Ko‘rsatilmagan')}\n"
            f"💰 Narx: <b>{g['price']:,} so‘m</b>")
    if g["image_file_id"]:
        await call.message.answer_photo(g["image_file_id"], caption=text, reply_markup=game_detail_kb(game_id))
    else:
        await call.message.answer(text, reply_markup=game_detail_kb(game_id))
    await call.answer()

@router_shop.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery, state: FSMContext):
    try: gid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("Xato", show_alert=True); return
    g = get_game(gid)
    if not g:
        await call.answer("O‘yin mavjud emas", show_alert=True); return
    oid, code, amount = create_order(call.from_user.id, gid)
    await state.update_data(order_id=oid)
    await call.message.answer(f"🧾 Buyurtma: <code>{code}</code>\n💰 Summa: <b>{amount:,} so‘m</b>\nTo‘lov usulini tanlang:", reply_markup=payment_kb(oid))
    await call.answer("Buyurtma yaratildi")


@router_shop.message(F.text == "🔎 QIDIRUV")
async def search_prompt(message: Message, state: FSMContext):
    await state.set_state(SearchFlow.query)
    await message.answer("🔎 Qidirilayotgan o‘yin nomini yozing:")

@router_shop.message(SearchFlow.query)
async def search_results(message: Message, state: FSMContext):
    query = (message.text or "").strip()
    await state.clear()
    if not query:
        await message.answer("Qidiruv matni bo‘sh bo‘lmasin."); return
    games = get_games(search=query, limit=8)
    if not games:
        await message.answer("😕 Bu nom bo‘yicha o‘yin topilmadi.")
        return
    await message.answer("🔎 <b>Qidiruv natijalari</b>", reply_markup=games_kb(games))


# ==================== PAYMENTS HANDLERS ====================

router_payments = Router()
class PaymentFlow(StatesGroup):
    receipt = State()

@router_payments.callback_query(F.data.startswith("method:"))
async def choose_method(call: CallbackQuery, state: FSMContext):
    _, method, oid_s = call.data.split(":")
    try: oid = int(oid_s)
    except ValueError:
        await call.answer("Buyurtma xato", show_alert=True); return
    order = get_order(oid)
    if not order or order["user_id"] != call.from_user.id or order["status"] not in ("pending","review"):
        await call.answer("Buyurtma topilmadi", show_alert=True); return
    card = get_setting("card_number", config.card_number)
    holder = get_setting("card_holder", config.card_holder)
    await state.update_data(order_id=oid, method=method)
    await state.set_state(PaymentFlow.receipt)
    await call.message.answer(
        f"💳 <b>To‘lov rekvizitlari</b>\n"
        f"🔢 Karta: <code>{html.escape(card)}</code>\n👤 Egasi: <b>{html.escape(holder)}</b>\n"
        f"💰 Summa: <b>{order['amount']:,} so‘m</b>\n"
        "To‘lovdan so‘ng chek rasmini yuboring. "
    )
    await call.answer()

@router_payments.message(PaymentFlow.receipt)
async def receipt(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    oid = data.get("order_id")
    order = get_order(oid) if oid else None
    if not order or order["user_id"] != message.from_user.id:
        await state.clear(); await message.answer("Buyurtma topilmadi.", reply_markup=main_menu()); return
    file_id, digest = await sha256_receipt(bot, message)
    if not file_id:
        await message.answer("Iltimos, chekni rasm yoki image fayl sifatida yuboring."); return
    try:
        create_payment(oid, message.from_user.id, order["amount"], data.get("method","card"), file_id, digest)
    except ValueError as e:
        await message.answer(f"🚫 {e}"); await state.clear(); return
    await bot.send_message(config.admin_id,
        f"💳 <b>Yangi to‘lov cheki</b>\nFoydalanuvchi: <code>{message.from_user.id}</code>\n"
        f"Buyurtma: <code>{order['order_code']}</code>\nO‘yin: <b>{html.escape(order['game_name'])}</b>\n"
        f"Summa: <b>{order['amount']:,} so‘m</b>\nSHA-256: <code>{digest or 'mavjud emas'}</code>",
        reply_markup=admin_order_kb(oid))
    await bot.send_photo(config.admin_id, file_id, caption=f"Chek | {order['order_code']}")
    await state.clear()
    await message.answer("✅ Chekingiz adminga yuborildi. Tekshiruv natijasi shu bot orqali xabar qilinadi.", reply_markup=main_menu())


# ==================== ORDERS HANDLERS ====================

router_orders = Router()
STATUS = {"pending":"🟡 Kutilmoqda","review":"🔵 Tekshirilmoqda","paid":"🟢 To‘landi","done":"✅ Bajarildi","rejected":"🔴 Rad etildi","cancelled":"⚫ Bekor qilindi"}

@router_orders.message(F.text == "📦 BUYURTMALARIM")
async def orders(message: Message):
    rows = user_orders(message.from_user.id)
    if not rows:
        await message.answer("Hozircha buyurtmalaringiz yo‘q.", reply_markup=main_menu()); return
    text = "📦 <b>Buyurtmalarim</b>\n" + "\n".join(
        f"• <code>{r['order_code']}</code> — {r['game_name']} — {r['amount']:,} so‘m\n  {STATUS.get(r['status'],r['status'])}" for r in rows)
    await message.answer(text, reply_markup=main_menu())

@router_orders.callback_query(F.data.startswith("admin:"))
async def admin_decision(call: CallbackQuery, bot):
    if call.from_user.id != config.admin_id:
        await call.answer("Ruxsat yo‘q", show_alert=True); return
    _, action, oid_s = call.data.split(":")
    try: oid = int(oid_s)
    except ValueError:
        await call.answer("ID noto‘g‘ri", show_alert=True); return
    row = approve(oid, call.from_user.id) if action == "ok" else reject(oid, call.from_user.id)
    if not row:
        await call.answer("Buyurtma allaqachon ko‘rib chiqilgan", show_alert=True); return
    if action == "ok":
        await bot.send_message(row["user_id"], f"✅ To‘lov tasdiqlandi!\n🎮 {row['game_name']}\n🔗 MOD: {row['mod_url']}")
        mark_order_done(oid)
    else:
        await bot.send_message(row["user_id"], f"❌ To‘lov rad etildi. Savol uchun: {config.support_handle}")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Bajarildi")


@router_orders.callback_query(F.data.startswith("cancel:"))
async def cancel_order(call: CallbackQuery):
    try:
        oid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("Buyurtma ID xato", show_alert=True); return
    with db() as conn:
        row = conn.execute("SELECT user_id,status FROM orders WHERE id=?", (oid,)).fetchone()
        if not row or row["user_id"] != call.from_user.id:
            await call.answer("Buyurtma topilmadi", show_alert=True); return
        if row["status"] not in ("pending",):
            await call.answer("Bu buyurtmani bekor qilib bo‘lmaydi", show_alert=True); return
        conn.execute("UPDATE orders SET status='cancelled',updated_at=CURRENT_TIMESTAMP WHERE id=?", (oid,))
    await call.message.answer("⚫ Buyurtma bekor qilindi.")
    await call.answer("Bekor qilindi")


# ==================== PROFILE HANDLERS ====================

router_profile = Router()

@router_profile.message(F.text.in_({"👤 MENING PROFILIM", "👤 PROFILIM"}))
async def profile_page(message: Message):
    u = profile(message.from_user.id)
    if not u:
        await message.answer("Profil topilmadi."); return
    orders = user_orders(message.from_user.id,1000)
    await message.answer(
        f"👤 <b>Profilim</b>\nIsm: {u['full_name']}\nUsername: @{u['username'] or 'yo‘q'}\n"
        f"ID: <code>{u['user_id']}</code>\n"
        f"Balans: <b>{u['balance']:,} so‘m</b>\nXaridlar: {sum(1 for x in orders if x['status']=='done')} ta\n"
        f"Takliflar: {referral_total(message.from_user.id)} ta",
        reply_markup=main_menu())


@router_profile.message(F.text == "💳 BALANSIM")
async def balance_page(message: Message):
    u = profile(message.from_user.id)
    amount = u["balance"] if u else 0
    await message.answer(f"💳 Balansingiz: <b>{amount:,} so‘m</b>", reply_markup=main_menu())


# ==================== REFERRAL HANDLERS ====================

router_referral = Router()

@router_referral.message(F.text.in_({"🤝 DO‘ST TAKLIF QILISH","🤝 Do‘st taklif qilish"}))
async def referral(message: Message, bot: Bot):
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{message.from_user.id}"
    count = referral_total(message.from_user.id)
    await message.answer(
        f"🤝 <b>Do‘st taklif qilish</b>\nShaxsiy havolangiz:\n<code>{link}</code>\n"
        f"👥 Takliflaringiz: <b>{count}</b>\nDo‘stlaringizni havola orqali taklif qiling.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="📨 Do‘stga yuborish", url=f"https://t.me/share/url?url={link}")
        ]]))


# ==================== SUPPORT HANDLERS ====================

router_support = Router()

@router_support.message(F.text == "💬 YORDAM")
async def help_page(message: Message, state: FSMContext):
    await state.set_state(LegacyQuestionFlow.question)
    await message.answer("💬 Savol yoki muammoingizni shu yerga yozib qoldiring.")

@router_support.message(F.text == "📢 TELEGRAM KANAL")
async def channel(message: Message):
    await message.answer("📢 Rasmiy kanalimiz:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Kanalga o‘tish", url=config.channel_url)
    ]]))



# ==================== ESKI TELEGRAM MENYUSI UCHUN MOSLIK ====================
class LegacyQuestionFlow(StatesGroup):
    question = State()

@router_shop.message(F.text == "🎮 O‘yin modlari (5 ming)")
async def legacy_games_menu(message: Message):
    games = get_games(limit=30)
    if not games:
        await message.answer("Hozircha o‘yinlar mavjud emas.", reply_markup=main_menu())
        return
    await message.answer(
        "🎮 <b>O‘yin modlari katalogi</b>\nKerakli o‘yinni tanlang:",
        reply_markup=games_kb(games)
    )

@router_payments.message(F.text == "💳 To‘lov rekvizitlari")
async def legacy_payment_info(message: Message):
    card = get_setting("card_number", config.card_number)
    holder = get_setting("card_holder", config.card_holder)
    await message.answer(
        "💳 <b>To‘lov rekvizitlari</b>\n"
        f"🔢 Karta: <code>{html.escape(card)}</code>\n"
        f"👤 Egasi: <b>{html.escape(holder)}</b>\n"
        f"💰 Mod narxi: <b>{config.default_price:,} so‘m</b>",
        reply_markup=main_menu()
    )

@router_support.message(F.text == "❓ Savol berish")
async def legacy_question_start(message: Message, state: FSMContext):
    await state.set_state(LegacyQuestionFlow.question)
    await message.answer(
        "❓ <b>Savol berish</b>\nSavolingizni yozib yuboring. Admin javob beradi."
    )

@router_support.message(LegacyQuestionFlow.question)
async def legacy_question_receive(message: Message, state: FSMContext, bot: Bot):
    if not message.from_user:
        await state.clear()
        return
    sent = await bot.send_message(
        config.admin_id,
        "❓ <b>Yangi savol</b>\n"
        f"👤 {html.escape(message.from_user.full_name)}\n"
        f"🆔 <code>{message.from_user.id}</code>\n"
        f"💬 {html.escape(message.text or message.caption or '[media]')}\n"
        "<i>Javob berish uchun Reply qiling.</i>"
    )
    remember_reply_target(sent.message_id, message.from_user.id)
    if not message.text:
        forwarded = await message.forward(config.admin_id)
        remember_reply_target(forwarded.message_id, message.from_user.id)
    await state.clear()
    await message.answer(
        "✅ Yuborildi. Admin javobini shu botdan olasiz.",
        reply_markup=main_menu()
    )

@router_support.message(F.text == "🏆 Kanal va hurmat")
async def legacy_community(message: Message):
    await message.answer(
        "🏆 <b>Taksi Toshkent hamjamiyati</b>\n"
        "📢 Kanal va 💬 chatimizga qo‘shiling!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kanalga o‘tish", url=config.channel_url)],
            [InlineKeyboardButton(text="💬 Chatga kirish", url=os.getenv("CHAT_URL", "https://t.me/+B_ertA8edFkwOTcy"))]
        ])
    )

# ==================== ADMIN HANDLERS ====================

router_admin = Router()
class AdminFlow(StatesGroup):
    price = State()
    add_game_name = State()
    add_game_category = State()
    add_game_price = State()
    add_game_url = State()
    add_game_description = State()
    add_game_confirm = State()
    edit_game_value = State()


def admin_categories_kb():
    rows = [
        [InlineKeyboardButton(text=f"🎮 {cat}", callback_data=f"admgcat:{i}")]
        for i, cat in enumerate(CATEGORIES)
    ]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="admgcancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_game_confirm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ O‘yinni qo‘shish", callback_data="admgconfirm")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="admgcancel")]
    ])

def is_admin(uid): return uid == config.admin_id

@router_admin.message(Command("admin"))
@router_admin.message(F.text == "🛠 ADMIN PANEL")
async def panel(message: Message):
    if not is_admin(message.from_user.id): return
    s = admin_stats()
    await message.answer(
        f"🛠 <b>ADMIN PANEL</b>\n👥 Foydalanuvchilar: {s['users']} (bugun {s['today_users']})\n"
        f"📦 Buyurtmalar: {s['orders']} (bugun {s['today_orders']})\n"
        f"💰 Tushum: {s['revenue']:,} so‘m\n🟡 Kutilayotgan: {s['pending']}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎮 O‘yinlar",callback_data="adm:games")],
            [InlineKeyboardButton(text="➕ O‘yin qo‘shish",callback_data="adm:add")],
            [InlineKeyboardButton(text="📊 Yangilash",callback_data="adm:stats")]
        ]))

@router_admin.callback_query(F.data.startswith("adm:"))
async def admin_actions(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q",show_alert=True); return
    action=call.data.split(":")[1]
    if action in ("games","stats"):
        if action=="stats":
            s=admin_stats(); await call.message.answer(f"👥 {s['users']} | 📦 {s['orders']} | 💰 {s['revenue']:,} so‘m")
        else:
            rows=admin_games()
            if not rows: await call.message.answer("O‘yin yo‘q.")
            for g in rows:
                await call.message.answer(f"🎮 <b>{html.escape(g['name'])}</b> | {g['price']:,} so‘m | ID <code>{g['id']}</code>",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="✏️ O‘yinni tahrirlash", callback_data=f"admedit:{g['id']}")],
                        [InlineKeyboardButton(text="🗑 O‘yinni olib tashlash", callback_data=f"admdelete:{g['id']}")],
                    ]))
    elif action=="add":
        await state.clear()
        await state.set_state(AdminFlow.add_game_name)
        await call.message.answer("🎮 <b>Yangi o‘yin qo‘shish</b>\n\n1/5. O‘yin nomini yuboring:")
    await call.answer()

@router_admin.callback_query(F.data.startswith("admedit:"))
async def edit_game_menu(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    try:
        gid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("O‘yin ID xato", show_alert=True)
        return
    with db() as conn:
        game = conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
    if not game:
        await call.answer("O‘yin topilmadi", show_alert=True)
        return
    await state.clear()
    await state.update_data(edit_game_id=gid)
    await call.message.answer(
        f"✏️ <b>{html.escape(game['name'])}</b> — qaysi ma’lumotni o‘zgartiramiz?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Nomi", callback_data="admf:name"),
             InlineKeyboardButton(text="📂 Kategoriya", callback_data="admf:category")],
            [InlineKeyboardButton(text="💰 Narxi", callback_data="admf:price"),
             InlineKeyboardButton(text="🔗 MOD_URL", callback_data="admf:mod_url")],
            [InlineKeyboardButton(text="📝 Tavsifi", callback_data="admf:description")],
            [InlineKeyboardButton(text="✨ MOD nimalar qiladi?", callback_data="admf:mod_features")],
        ])
    )
    await call.answer()


@router_admin.callback_query(F.data.startswith("admf:"))
async def edit_game_field_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    field = call.data.split(":", 1)[1]
    if field == "category":
        rows = [[InlineKeyboardButton(text=f"🎮 {cat}", callback_data=f"admeditcat:{i}")]
                for i, cat in enumerate(CATEGORIES)]
        await call.message.answer("Yangi kategoriyani tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        await call.answer()
        return
    prompts = {
        "name": "Yangi o‘yin nomini yuboring:",
        "price": "Yangi narxni raqam bilan yuboring:",
        "mod_url": "Yangi MOD_URL havolasini yuboring:",
        "description": "Yangi tavsifni yuboring:",
        "mod_features": "MOD nimalar qilishini yozing. Masalan: cheksiz pul, barcha mashinalar ochiq.",
    }
    if field not in prompts:
        await call.answer("Maydon topilmadi", show_alert=True)
        return
    await state.update_data(edit_field=field)
    await state.set_state(AdminFlow.edit_game_value)
    await call.message.answer(prompts[field])
    await call.answer()


@router_admin.callback_query(F.data.startswith("admeditcat:"))
async def edit_game_category(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    data = await state.get_data()
    if "edit_game_id" not in data:
        await call.answer("Tahrirlash muddati tugagan", show_alert=True)
        return
    try:
        category = CATEGORIES[int(call.data.split(":")[1])]
        update_game_field(data["edit_game_id"], "category", category)
    except (ValueError, IndexError) as exc:
        await call.answer(str(exc) or "Kategoriya xato", show_alert=True)
        return
    log_admin(call.from_user.id, "game_edit", f"{data['edit_game_id']}:category")
    await call.message.answer(f"✅ Kategoriya yangilandi: {html.escape(category)}")
    await call.answer("Saqlandi")


@router_admin.message(AdminFlow.edit_game_value)
async def edit_game_value_save(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    field = data.get("edit_field")
    value = (message.text or "").strip()
    if not value:
        await message.answer("Qiymat bo‘sh bo‘lmasin. Qayta yuboring.")
        return
    if field == "price":
        try:
            value = int(value.replace(" ", "").replace(",", ""))
            if value <= 0:
                raise ValueError
        except ValueError:
            await message.answer("Narxni 0 dan katta butun son bilan yuboring.")
            return
    elif field == "mod_url" and not value.startswith(("https://", "http://")):
        await message.answer("To‘liq havola yuboring (https:// bilan).")
        return
    try:
        update_game_field(data["edit_game_id"], field, value)
    except sqlite3.IntegrityError:
        await message.answer("Bu nomdagi o‘yin allaqachon mavjud.")
        return
    log_admin(message.from_user.id, "game_edit", f"{data['edit_game_id']}:{field}")
    await state.clear()
    await message.answer("✅ O‘yin ma’lumoti yangilandi.")


@router_admin.callback_query(F.data.startswith("admdelete:"))
async def delete_game_prompt(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    try:
        gid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("ID xato", show_alert=True)
        return
    with db() as conn:
        game = conn.execute("SELECT name FROM games WHERE id=?", (gid,)).fetchone()
    if not game:
        await call.answer("O‘yin topilmadi", show_alert=True)
        return
    await call.message.answer(
        f"🗑 <b>{html.escape(game['name'])}</b> o‘yinini do‘kondan olib tashlaysizmi?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, olib tashla", callback_data=f"admdeleteyes:{gid}"),
            InlineKeyboardButton(text="❌ Yo‘q", callback_data="admdeletecancel")
        ]])
    )
    await call.answer()


@router_admin.callback_query(F.data.startswith("admdeleteyes:"))
async def delete_game_confirm(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    try:
        gid = int(call.data.split(":")[1])
        name = delete_game(gid)
    except ValueError:
        name = None
    if not name:
        await call.answer("O‘yin topilmadi", show_alert=True)
        return
    log_admin(call.from_user.id, "game_delete", name)
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.answer(f"🗑 «{html.escape(name)}» do‘kondan olib tashlandi.")
    await call.answer("Olib tashlandi")


@router_admin.callback_query(F.data == "admdeletecancel")
async def delete_game_cancel(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Bekor qilindi")


@router_admin.callback_query(F.data.startswith("admprice:"))
async def price_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id): await call.answer("Ruxsat yo‘q",show_alert=True); return
    try: gid=int(call.data.split(":")[1])
    except ValueError: await call.answer("Xato"); return
    await state.update_data(game_id=gid); await state.set_state(AdminFlow.price)
    await call.message.answer("Yangi narxni so‘mda yuboring."); await call.answer()

@router_admin.message(AdminFlow.price)
async def price_save(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    try: price=int(message.text)
    except (ValueError,TypeError): await message.answer("Faqat butun son yuboring."); return
    if price<=0: await message.answer("Narx musbat bo‘lsin."); return
    gid=(await state.get_data())["game_id"]; set_game_price(gid,price); log_admin(message.from_user.id,"game_price",f"{gid}:{price}")
    await state.clear(); await message.answer("✅ Narx yangilandi.")

@router_admin.message(AdminFlow.add_game_name)
async def add_game_name_step(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    name = (message.text or "").strip()
    if not name:
        await message.answer("O‘yin nomini matn ko‘rinishida yuboring.")
        return
    await state.update_data(new_game_name=name)
    await state.set_state(AdminFlow.add_game_category)
    await message.answer("📂 2/5. O‘yin kategoriyasini tanlang:", reply_markup=admin_categories_kb())


@router_admin.callback_query(F.data.startswith("admgcat:"))
async def add_game_category_step(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    try:
        index = int(call.data.split(":", 1)[1])
        category = CATEGORIES[index]
    except (ValueError, IndexError):
        await call.answer("Kategoriya noto‘g‘ri", show_alert=True)
        return
    if await state.get_state() != AdminFlow.add_game_category.state:
        await call.answer("Bu amal eskirgan. Qaytadan boshlang.", show_alert=True)
        return
    await state.update_data(new_game_category=category)
    await state.set_state(AdminFlow.add_game_price)
    await call.message.answer(f"✅ Kategoriya: <b>{html.escape(category)}</b>\n\n💰 3/5. O‘yin narxini so‘mda yuboring:")
    await call.answer()


@router_admin.message(AdminFlow.add_game_price)
async def add_game_price_step(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        price = int((message.text or "").strip().replace(" ", "").replace(",", ""))
    except ValueError:
        await message.answer("Narxni faqat raqam bilan yuboring. Masalan: 5000")
        return
    if price <= 0:
        await message.answer("Narx 0 dan katta bo‘lishi kerak.")
        return
    await state.update_data(new_game_price=price)
    await state.set_state(AdminFlow.add_game_url)
    await message.answer("🔗 4/5. MOD_URL havolasini yuboring (https:// bilan boshlansin):")


@router_admin.message(AdminFlow.add_game_url)
async def add_game_url_step(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    url = (message.text or "").strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        await message.answer("Havola noto‘g‘ri. To‘liq MOD_URL yuboring (https:// bilan).")
        return
    await state.update_data(new_game_url=url)
    await state.set_state(AdminFlow.add_game_description)
    await message.answer(
        "📝 Oxirgi qadam: tavsif va MOD imkoniyatlarini bitta xabarda yozing.\n"
        "Masalan: «Poyga o‘yini. MOD: cheksiz pul, barcha mashinalar ochiq».\n"
        "Kerak bo‘lmasa «Tavsifsiz» deb yozing.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="Tavsifsiz")], [KeyboardButton(text="❌ Bekor qilish")]],
            resize_keyboard=True,
            one_time_keyboard=True
        )
    )


@router_admin.message(AdminFlow.add_game_description)
async def add_game_description_step(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    description = (message.text or "").strip()
    if not description:
        await message.answer("Tavsifni yozing yoki «Tavsifsiz» tugmasini bosing.")
        return
    if description == "❌ Bekor qilish":
        await state.clear()
        await message.answer("O‘yin qo‘shish bekor qilindi.", reply_markup=main_menu())
        return
    if description.lower() == "tavsifsiz":
        description = ""
        mod_features = ""
    elif "MOD:" in description.upper():
        split_at = description.upper().find("MOD:")
        mod_features = description[split_at + 4:].strip()
        description = description[:split_at].strip()
    else:
        mod_features = description
    await state.update_data(new_game_description=description, new_game_mod_features=mod_features)
    data = await state.get_data()
    await state.set_state(AdminFlow.add_game_confirm)
    summary = (
        "📋 <b>O‘yin ma’lumotlarini tekshiring:</b>\n\n"
        f"🎮 Nomi: <b>{html.escape(data['new_game_name'])}</b>\n"
        f"📂 Kategoriya: <b>{html.escape(data['new_game_category'])}</b>\n"
        f"💰 Narx: <b>{data['new_game_price']:,} so‘m</b>\n"
        f"🔗 MOD_URL: {html.escape(data['new_game_url'])}\n"
        f"📝 Tavsif: {html.escape(description or 'Tavsifsiz')}\n\n"
        "Ma’lumotlar to‘g‘rimi?"
    )
    await message.answer(summary, reply_markup=admin_game_confirm_kb())


@router_admin.callback_query(F.data == "admgconfirm")
async def add_game_confirm(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    if await state.get_state() != AdminFlow.add_game_confirm.state:
        await call.answer("Tasdiqlash muddati tugagan. Qaytadan boshlang.", show_alert=True)
        return
    data = await state.get_data()
    try:
        add_game(data["new_game_name"], data["new_game_category"], data["new_game_price"],
                 data["new_game_url"], data.get("new_game_description", ""),
                 data.get("new_game_mod_features", ""))
    except sqlite3.IntegrityError:
        await state.clear()
        await call.message.answer("❌ Bu nomdagi o‘yin bazada mavjud. Boshqa nom bilan qayta qo‘shing.", reply_markup=main_menu())
        await call.answer()
        return
    except Exception as exc:
        await call.answer("Saqlashda xatolik", show_alert=True)
        await call.message.answer(f"❌ O‘yin qo‘shilmadi: {html.escape(str(exc))}")
        return
    log_admin(call.from_user.id, "game_add", data["new_game_name"])
    await state.clear()
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.answer("✅ O‘yin muvaffaqiyatli qo‘shildi!", reply_markup=main_menu())
    await call.answer("Saqlandi!")


@router_admin.callback_query(F.data == "admgcancel")
async def add_game_cancel(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Ruxsat yo‘q", show_alert=True)
        return
    await state.clear()
    await call.message.answer("↩️ O‘yin qo‘shish bekor qilindi.", reply_markup=main_menu())
    await call.answer("Bekor qilindi")


@router_admin.message(F.from_user.id == config.admin_id, F.text == "❌ Bekor qilish")
async def add_game_cancel_text(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("↩️ O‘yin qo‘shish bekor qilindi.", reply_markup=main_menu())


# ==================== QO'SHIMCHA ESKI BOT FUNKSIYALARI ====================
REPLY_TARGET_USERS: dict[int, int] = {}
MAX_REPLY_MAP_SIZE = 5000

def remember_reply_target(admin_message_id: int, target_user_id: int) -> None:
    REPLY_TARGET_USERS[admin_message_id] = target_user_id
    while len(REPLY_TARGET_USERS) > MAX_REPLY_MAP_SIZE:
        REPLY_TARGET_USERS.pop(next(iter(REPLY_TARGET_USERS)), None)

async def send_admin_reply_payload(bot: Bot, target_user_id: int, reply_msg: Message) -> bool:
    header = "📩 <b>Admin javobi:</b>"
    if reply_msg.text:
        await bot.send_message(target_user_id, f"{header}\n{html.escape(reply_msg.text)}")
        return True
    if reply_msg.photo:
        caption = f"{header}\n{html.escape(reply_msg.caption)}" if reply_msg.caption else header
        await bot.send_photo(target_user_id, reply_msg.photo[-1].file_id, caption=caption)
        return True
    if reply_msg.document:
        caption = f"{header}\n{html.escape(reply_msg.caption)}" if reply_msg.caption else header
        await bot.send_document(target_user_id, reply_msg.document.file_id, caption=caption)
        return True
    return False

class AdminActivityMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: Dict[str, Any]):
        if not isinstance(event, Message):
            return await handler(event, data)
        bot: Bot | None = data.get("bot")
        if not bot or not event.from_user or event.from_user.id == config.admin_id:
            return await handler(event, data)
        original_send = bot.send_message
        replies = []
        async def tracked_send(*args, **kwargs):
            sent = await original_send(*args, **kwargs)
            if sent.chat.id == event.chat.id:
                replies.append(sent.text or sent.caption or f"[{sent.content_type}]")
            return sent
        bot.send_message = tracked_send
        try:
            return await handler(event, data)
        finally:
            bot.send_message = original_send
            user = event.from_user
            user_text = html.escape(event.text or event.caption or f"[{event.content_type}]")
            answer_text = "\n---\n".join(html.escape(x) for x in replies) if replies else "(qo‘shimcha matn yo‘q)"
            log_text = (
                "👁 <b>Faollik jurnali</b>\n"
                f"👤 {html.escape(user.full_name)} (@{html.escape(user.username or 'yo‘q')})\n"
                f"🆔 <code>{user.id}</code>\n"
                f"💬 <b>Foydalanuvchi:</b>\n{user_text}\n"
                f"🤖 <b>Bot javobi:</b>\n{answer_text}\n"
                "<i>Javob yozish uchun ushbu xabarga Reply qiling.</i>"
            )
            try:
                sent = await original_send(chat_id=config.admin_id, text=log_text[:4000])
                remember_reply_target(sent.message_id, user.id)
                if not event.text:
                    forwarded = await event.forward(config.admin_id)
                    remember_reply_target(forwarded.message_id, user.id)
            except Exception:
                logging.exception("Admin activity log yuborilmadi")

@router_admin.message(F.from_user.id == config.admin_id, F.reply_to_message)
async def admin_reply_to_user(message: Message, bot: Bot):
    target = REPLY_TARGET_USERS.get(message.reply_to_message.message_id)
    if not target:
        await message.answer("⚠️ Bu xabarning foydalanuvchisi topilmadi. Bot qayta ishga tushgan bo‘lishi mumkin.")
        return
    try:
        if await send_admin_reply_payload(bot, target, message):
            await message.answer("✅ Javob foydalanuvchiga yuborildi.")
        else:
            await message.answer("Matn, rasm yoki fayl yuboring.")
    except Exception as exc:
        await message.answer(f"❌ Xatolik: {html.escape(str(exc))}")

@router_admin.message(F.from_user.id == config.admin_id, Command("mod"))
async def admin_get_mod_link(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        names = "\n".join(f"• <code>{html.escape(n)}</code>" for n in LEGACY_GAMES)
        await message.answer("🔗 <b>Mod havolasi</b>\n/mod O‘yin nomi\n" + names)
        return
    q = parts[1].lower()
    match = next(((n, u[0]) for n, u in LEGACY_GAMES.items() if q in n.lower()), None)
    if not match:
        await message.answer("O‘yin topilmadi.")
        return
    await message.answer(f"🎮 <b>{html.escape(match[0])}</b>\n🔗 {html.escape(match[1])}")

@router_orders.callback_query(F.data.startswith("balancebuy:"))
async def balance_buy(call: CallbackQuery, bot: Bot):
    try:
        gid = int(call.data.split(":")[1])
        game = get_game(gid)
        if not game:
            await call.answer("O‘yin topilmadi", show_alert=True); return
        bought, code = buy_with_balance(call.from_user.id, gid)
        await bot.send_message(call.from_user.id,
            f"✅ Balansdan xarid qilindi!\n🎮 {html.escape(bought['name'])}\n"
            f"🧾 Buyurtma: <code>{code}</code>\n🔗 MOD: {html.escape(bought['mod_url'])}")
        await call.answer("Xarid muvaffaqiyatli!")
    except ValueError as exc:
        await call.answer(str(exc), show_alert=True)
    except Exception:
        logging.exception("Balans xaridi xatosi")
        await call.answer("Xatolik yuz berdi", show_alert=True)

@router_orders.message(F.text == "❌ Bekor qilish")
async def cancel_pending_text(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("↩️ Amal bekor qilindi.", reply_markup=main_menu())



# ==================== ISHGA TUSHIRISH ====================
dp = Dispatcher()
# Faqat yordam orqali yuborilgan savollar adminga uzatiladi.
for r in (router_start, router_shop, router_payments, router_orders,
          router_profile, router_referral, router_support, router_admin):
    dp.include_router(r)

async def health_handler(request: web.Request):
    return web.json_response({"status": "ok", "service": "mod-game-store"})

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.port)
    await site.start()
    return runner

async def main():
    if not config.bot_token:
        raise RuntimeError("BOT_TOKEN .env faylida ko‘rsatilmagan.")
    init_db()
    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    runner = await start_web_server()
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
