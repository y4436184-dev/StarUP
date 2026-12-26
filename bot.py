import asyncio
import hashlib
import hmac
import json
import logging
import os
import random
import time
from urllib.parse import parse_qsl

import aiohttp
import asyncpg
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret_77")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
PORT = int(os.getenv("PORT", "8080"))

TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_TO_STARS = 50
STARS_TO_RUB = 1.5
NFT_FEE_XTR = 25
REQUIRED_CHANNEL = "@COHOCTbKANAL"
START_STICKER = os.getenv("START_STICKER", "")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)
pool: asyncpg.Pool | None = None

GIFTS = {
    "bear": {"name": "🧸 Мишка", "price": 15, "nft": False},
    "heart": {"name": "💝 Сердце", "price": 15, "nft": False},
    "rose": {"name": "🌹 Роза", "price": 25, "nft": False},
    "cake": {"name": "🎂 Торт", "price": 50, "nft": False},
    "rocket": {"name": "🚀 Ракета", "price": 50, "nft": False},
    "trophy": {"name": "🏆 Кубок", "price": 100, "nft": False},
    "ring": {"name": "💍 Кольцо", "price": 100, "nft": False},
    "diamond": {"name": "💎 Бриллиант", "price": 100, "nft": False},
    "lolpop": {"name": "🍭 Lol Pop NFT", "price": 150, "nft": True},
    "calendar": {"name": "📅 Desk Calendar NFT", "price": 180, "nft": True},
    "candle": {"name": "🍬 B-Day Candle NFT", "price": 200, "nft": True},
    "tophat": {"name": "🎩 Top Hat NFT", "price": 350, "nft": True},
    "watch": {"name": "⌚ Swiss Watch NFT", "price": 550, "nft": True},
    "signet": {"name": "💍 Signet Ring NFT", "price": 750, "nft": True},
    "cigar": {"name": "🍾 Vintage Cigar NFT", "price": 1100, "nft": True},
    "cap": {"name": "🧢 Durov's Cap NFT", "price": 2500, "nft": True},
    "pepe": {"name": "🐸 Plush Pepe NFT", "price": 8500, "nft": True},
}

CASES = {
    "free": {
        "name": "Бесплатный кейс",
        "cost": 0,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 1, "label": "1 ⭐", "w": 45},
            {"type": "stars", "val": 2, "label": "2 ⭐", "w": 30},
            {"type": "stars", "val": 3, "label": "3 ⭐", "w": 15},
            {"type": "stars", "val": 5, "label": "5 ⭐", "w": 8},
            {"type": "gift", "val": "bear", "label": "🧸 Мишка", "w": 2},
        ],
    },
    "farm": {
        "name": "🔥 Фарм Кейс",
        "cost": 1,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 0, "label": "0 ⭐", "w": 34},
            {"type": "stars", "val": 1, "label": "1 ⭐", "w": 38},
            {"type": "stars", "val": 2, "label": "2 ⭐", "w": 20},
            {"type": "stars", "val": 3, "label": "3 ⭐", "w": 6},
            {"type": "stars", "val": 5, "label": "5 ⭐", "w": 2},
        ],
    },
    "rub": {
        "name": "💵 Рублёвый Кейс",
        "cost": 15,
        "cur": "rub",
        "items": [
            {"type": "rub", "val": 5, "label": "5 ₽", "w": 42},
            {"type": "rub", "val": 15, "label": "15 ₽", "w": 32},
            {"type": "rub", "val": 30, "label": "30 ₽", "w": 18},
            {"type": "rub", "val": 75, "label": "75 ₽", "w": 6},
            {"type": "gift", "val": "bear", "label": "🧸 Мишка", "w": 2},
        ],
    },
    "ton": {
        "name": "💠 TON Case",
        "cost": 10,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 4, "label": "4 ⭐", "w": 44},
            {"type": "stars", "val": 10, "label": "10 ⭐", "w": 30},
            {"type": "gift", "val": "bear", "label": "🧸 Мишка", "w": 16},
            {"type": "gift", "val": "rose", "label": "🌹 Роза", "w": 7},
            {"type": "gift", "val": "rocket", "label": "🚀 Ракета", "w": 2},
            {"type": "gift", "val": "diamond", "label": "💎 Бриллиант", "w": 1},
        ],
    },
    "gift": {
        "name": "🎁 Gift Box",
        "cost": 15,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 6, "label": "6 ⭐", "w": 42},
            {"type": "gift", "val": "bear", "label": "🧸 Мишка", "w": 25},
            {"type": "gift", "val": "heart", "label": "💝 Сердце", "w": 20},
            {"type": "gift", "val": "rose", "label": "🌹 Роза", "w": 10},
            {"type": "gift", "val": "cake", "label": "🎂 Торт", "w": 3},
        ],
    },
    "nft": {
        "name": "💎 Luxury NFT",
        "cost": 50,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 10, "label": "10 ⭐", "w": 35},
            {"type": "stars", "val": 15, "label": "15 ⭐", "w": 35},
            {"type": "stars", "val": 20, "label": "20 ⭐", "w": 20},
            {"type": "gift", "val": "lolpop", "label": "🍭 Lol Pop NFT", "w": 5},
            {"type": "gift", "val": "calendar", "label": "📅 Calendar NFT", "w": 3},
            {"type": "gift", "val": "candle", "label": "🍬 Candle NFT", "w": 2},
        ],
    },
    "durov": {
        "name": "🎩 Durov's Case",
        "cost": 150,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 45, "label": "45 ⭐", "w": 45},
            {"type": "stars", "val": 90, "label": "90 ⭐", "w": 30},
            {"type": "gift", "val": "tophat", "label": "🎩 Top Hat NFT", "w": 15},
            {"type": "gift", "val": "watch", "label": "⌚ Swiss Watch NFT", "w": 7},
            {"type": "gift", "val": "cap", "label": "🧢 Durov's Cap NFT", "w": 3},
        ],
    },
    "pepe": {
        "name": "🐸 Pepe Royal",
        "cost": 500,
        "cur": "stars",
        "items": [
            {"type": "stars", "val": 150, "label": "150 ⭐", "w": 50},
            {"type": "gift", "val": "signet", "label": "💍 Signet Ring NFT", "w": 25},
            {"type": "gift", "val": "cigar", "label": "🍾 Vintage Cigar NFT", "w": 15},
            {"type": "gift", "val": "cap", "label": "🧢 Durov's Cap NFT", "w": 8},
            {"type": "gift", "val": "pepe", "label": "🐸 Plush Pepe NFT", "w": 2},
        ],
    },
}

COW_MODES = {
    "easy": {"lanes": 4, "mults": [1.22, 1.55, 2.0, 2.6, 3.4, 4.5, 6.0]},
    "med": {"lanes": 3, "mults": [1.38, 1.95, 2.8, 4.1, 6.0, 8.8, 13.0]},
    "hard": {"lanes": 2, "mults": [1.85, 3.5, 6.8, 13.0, 25.0, 48.0, 85.0]},
}

PVP_STATE = {"bets": [], "end_ts": 0, "last_winner": None, "spin_deg": 0}


async def init_db():
    global pool
    dsn = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                stars DOUBLE PRECISION DEFAULT 0,
                rub DOUBLE PRECISION DEFAULT 0,
                ref_by BIGINT,
                refs INT DEFAULT 0,
                last_free BIGINT DEFAULT 0,
                created_at BIGINT DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS inventory (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                gift_key TEXT,
                status TEXT DEFAULT 'owned',
                created_at BIGINT DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                channel TEXT UNIQUE,
                title TEXT,
                reward DOUBLE PRECISION DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS user_tasks (
                user_id BIGINT,
                task_id INT,
                PRIMARY KEY (user_id, task_id)
            );
            CREATE TABLE IF NOT EXISTS promos (
                code TEXT PRIMARY KEY,
                reward DOUBLE PRECISION,
                uses_left INT
            );
            CREATE TABLE IF NOT EXISTS promo_uses (
                user_id BIGINT,
                code TEXT,
                PRIMARY KEY (user_id, code)
            );
            CREATE TABLE IF NOT EXISTS drops (
                id SERIAL PRIMARY KEY,
                user_name TEXT,
                item_label TEXT,
                created_at BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_txs (
                tx_hash TEXT PRIMARY KEY,
                user_id BIGINT,
                amount_ton DOUBLE PRECISION
            );
        """)
        await c.execute(
            "INSERT INTO tasks (channel, title, reward) VALUES ($1, $2, 1) ON CONFLICT (channel) DO NOTHING",
            REQUIRED_CHANNEL,
            "Подписка на основной канал @COHOCTbKANAL",
        )


def verify_tg(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = parsed.pop("hash", None)
        if not hash_val:
            return None
        lines = [f"{k}={v}" for k, v in sorted(parsed.items())]
        data_check = chr(10).join(lines)
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, hash_val):
            return None
        return json.loads(parsed.get("user", "{}"))
    except Exception:
        return None


async def ensure_user(u: dict, ref_by: int | None = None):
    uid = int(u["id"])
    uname = u.get("username") or ""
    fname = u.get("first_name") or "Игрок"
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT user_id FROM users WHERE user_id=$1", uid)
        if not row:
            valid_ref = ref_by if (ref_by and ref_by != uid) else None
            await c.execute(
                "INSERT INTO users (user_id, username, first_name, ref_by, created_at) VALUES ($1,$2,$3,$4,$5)",
                uid, uname, fname, valid_ref, int(time.time()),
            )
            if valid_ref:
                await c.execute("UPDATE users SET refs = refs + 1, stars = stars + 1 WHERE user_id=$1", valid_ref)
        else:
            await c.execute("UPDATE users SET username=$1, first_name=$2 WHERE user_id=$3", uname, fname, uid)


async def add_drop(fname: str, label: str):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops (user_name, item_label, created_at) VALUES ($1,$2,$3)", fname, label, now)
        await c.execute("DELETE FROM drops WHERE created_at < $1 OR id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10)", now - 86400)


async def check_sub(user_id: int, channel: str) -> bool:
    try:
        m = await bot.get_chat_member(channel, user_id)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False


def calc_bonus(stars: int) -> int:
    if stars < 10:
        return 0
    return min(10, stars // 10)


@router.message(CommandStart())
async def cmd_start(m: Message):
    parts = (m.text or "").split()
    ref = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    await ensure_user(m.from_user.model_dump(), ref)
    if START_STICKER:
        try:
            await m.answer_sticker(START_STICKER)
        except Exception:
            pass
    url = f"{BASE_URL}/app" if BASE_URL else "https://t.me"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUP", web_app=WebAppInfo(url=url))],
        [InlineKeyboardButton(text="📢 Наш канал", url="https://t.me/COHOCTbKANAL")],
    ])
    await m.answer(
        f"👋 Привет, <b>{m.from_user.first_name}</b>!\n\n"
        "Добро пожаловать в <b>StarUP</b> — открывай кейсы, играй в Коровку, Ракету, Апгрейд и PvP Арену, собирай реальные NFT Telegram и выводи через @cohoctb!",
        reply_markup=kb,
    )


@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Твой ID: <code>{m.from_user.id}</code>\n👑 Admin ID в настройках: <code>{ADMIN_ID}</code>")


@router.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет доступа. Твой ID: <code>{m.from_user.id}</code>")
    parts = (m.text or "").split()
    if len(parts) != 4:
        return await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ АКТИВАЦИИ</code>\nПример: <code>/promo RUBUP 2 50</code>")
    code = parts[1].upper()
    try:
        rew = float(parts[2])
        uses = int(parts[3])
    except ValueError:
        return await m.answer("Ошибка: награда и активации должны быть числами.")
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO promos (code, reward, uses_left) VALUES ($1,$2,$3) ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3",
            code, rew, uses,
        )
    await m.answer(f"🎟 Промокод <code>{code}</code> на <b>+{rew} ⭐</b> ({uses} акт.) успешно создан!")


@router.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) != 3:
        return await m.answer("Формат: <code>/give USER_ID СУММА</code>")
    uid, amt = int(parts[1]), float(parts[2])
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Начислено {amt} ⭐ пользователю <code>{uid}</code>.")


@router.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=2)
    if len(parts) < 3:
        return await m.answer("Формат: <code>/addtask @channel Описание задания</code>")
    ch, title = parts[1], parts[2]
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO tasks (channel, title, reward) VALUES ($1,$2,1) ON CONFLICT (channel) DO UPDATE SET title=$2",
            ch, title,
        )
    await m.answer(f"✅ Задание для {ch} добавлено (+1 ⭐).")


@router.message(F.sticker)
async def on_sticker(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"🎨 <code>file_id</code> стикера:\n<code>{m.sticker.file_id}</code>")


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)


@router.message(F.successful_payment)
async def on_payment(m: Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup:"):
        amt = int(payload.split(":")[1])
        bonus = calc_bonus(amt)
        total = amt + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", total, uid)
        await m.answer(f"✅ Баланс пополнен на <b>{amt} ⭐</b>" + (f" + <b>{bonus} ⭐</b> бонус!" if bonus else "!"))
    elif payload.startswith("nftfee:"):
        inv_id = int(payload.split(":")[1])
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE inventory SET status='withdrawn' WHERE id=$1 AND user_id=$2 RETURNING gift_key", inv_id, uid)
        if row:
            g = GIFTS.get(row["gift_key"], {"name": row["gift_key"], "price": 0})
            uname = f"@{m.from_user.username}" if m.from_user.username else f"ID {uid}"
            await m.answer(f"✅ Комиссия 25 ⭐ оплачена! Заявка на вывод <b>{g['name']}</b> создана. Напишите @cohoctb для получения.")
            try:
                await bot.send_message(ADMIN_ID, f"💎 <b>ЗАЯВКА НА ВЫВОД NFT</b>\nИгрок: {uname} (<code>{uid}</code>)\nПредмет: <b>{g['name']}</b> ({g['price']} ⭐)\nКомиссия 25 XTR оплачена ✅")
            except Exception:
                pass


async def handle_index(req: web.Request):
    path = os.path.join(os.path.dirname(__file__), "webapp", "index.html")
    if os.path.exists(path):
        return web.FileResponse(path)
    return web.Response(text="index.html not found", status=404)


async def api_state(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    await ensure_user(u)
    uid = int(u["id"])
    now = int(time.time())
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        inv = await c.fetch("SELECT id, gift_key FROM inventory WHERE user_id=$1 AND status='owned' ORDER BY id DESC", uid)
        tasks = await c.fetch("SELECT t.id, t.channel, t.title, t.reward, (ut.user_id IS NOT NULL) AS done FROM tasks t LEFT JOIN user_tasks ut ON t.id=ut.task_id AND ut.user_id=$1 ORDER BY t.id", uid)
        drops = await c.fetch("SELECT user_name, item_label FROM drops WHERE created_at >= $1 ORDER BY id DESC LIMIT 10", now - 86400)
    await tick_pvp()
    return web.json_response({
        "ok": True,
        "user": {
            "id": uid,
            "name": user["first_name"],
            "stars": round(user["stars"], 2),
            "rub": round(user["rub"], 2),
            "refs": user["refs"],
            "free_cd": max(0, 86400 - (now - user["last_free"])),
        },
        "inventory": [{"id": r["id"], "key": r["gift_key"], **GIFTS[r["gift_key"]]} for r in inv if r["gift_key"] in GIFTS],
        "gifts": GIFTS,
        "cases": CASES,
        "tasks": [dict(t) for t in tasks],
        "drops": [dict(d) for d in drops],
        "pvp": PVP_STATE,
        "ton_wallet": TON_WALLET,
        "ton_rate": TON_TO_STARS,
        "rub_rate": STARS_TO_RUB,
    })


async def api_open_case(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    cid = data.get("case_id", "farm")
    case = CASES.get(cid)
    if not case:
        return web.json_response({"ok": False, "err": "Кейс не найден"})
    now = int(time.time())
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if cid == "free":
            if now - user["last_free"] < 86400:
                return web.json_response({"ok": False, "err": "Бесплатный кейс ещё перезаряжается"})
            if not await check_sub(uid, REQUIRED_CHANNEL):
                return web.json_response({"ok": False, "err": f"Подпишись на {REQUIRED_CHANNEL}"})
            await c.execute("UPDATE users SET last_free=$1 WHERE user_id=$2", now, uid)
        else:
            col = "stars" if case["cur"] == "stars" else "rub"
            if user[col] < case["cost"]:
                return web.json_response({"ok": False, "err": "Недостаточно средств"})
            await c.execute(f"UPDATE users SET {col} = {col} - $1 WHERE user_id=$2", case["cost"], uid)

        items = case["items"]
        win = random.choices(items, weights=[i["w"] for i in items], k=1)[0]
        if win["type"] == "stars" and win["val"] > 0:
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win["val"], uid)
        elif win["type"] == "rub" and win["val"] > 0:
            await c.execute("UPDATE users SET rub = rub + $1 WHERE user_id=$2", win["val"], uid)
        elif win["type"] == "gift":
            await c.execute("INSERT INTO inventory (user_id, gift_key, status, created_at) VALUES ($1,$2,'owned',$3)", uid, win["val"], now)

        if win["val"] not in (0, "0"):
            await add_drop(user["first_name"], win["label"])
        upd = await c.fetchrow("SELECT stars, rub FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "win": win, "stars": round(upd["stars"], 2), "rub": round(upd["rub"], 2)})


async def api_cow(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    action = data.get("action")
    mode_key = data.get("mode", "easy")
    mode = COW_MODES.get(mode_key, COW_MODES["easy"])
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if action == "start":
            bet = float(data.get("bet", 1))
            if bet < 1 or user["stars"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet, uid)
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})
        elif action == "step":
            step = int(data.get("step", 0))
            lanes = mode["lanes"]
            safe = random.randint(0, lanes - 1) != 0
            mult = mode["mults"][min(step, len(mode["mults"]) - 1)]
            return web.json_response({"ok": True, "safe": safe, "mult": mult})
        elif action == "cashout":
            win_amt = round(float(data.get("win", 0)), 2)
            if win_amt > 0:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win_amt, uid)
                await add_drop(user["first_name"], f"{win_amt} ⭐ (Коровка)")
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})
    return web.json_response({"ok": False})


async def api_crash(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    action = data.get("action")
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if action == "start":
            bet = float(data.get("bet", 1))
            if bet < 1 or user["stars"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet, uid)
            r = random.random()
            crash_at = 1.0 if r < 0.08 else round(min(25.0, 0.94 / (1.0 - r)), 2)
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "crash_at": crash_at, "stars": round(upd["stars"], 2)})
        elif action == "cashout":
            win_amt = round(float(data.get("win", 0)), 2)
            if win_amt > 0:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win_amt, uid)
                await add_drop(user["first_name"], f"{win_amt} ⭐ (Ракета)")
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})
    return web.json_response({"ok": False})


async def api_upgrade(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    inv_id = data.get("inv_id")
    bet_stars = float(data.get("bet_stars", 0))
    target_gift = data.get("target_gift")
    target_mult = float(data.get("target_mult", 2.0))
    now = int(time.time())
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if inv_id:
            row = await c.fetchrow("SELECT gift_key FROM inventory WHERE id=$1 AND user_id=$2 AND status='owned'", int(inv_id), uid)
            if not row:
                return web.json_response({"ok": False, "err": "Предмет не найден"})
            stake = GIFTS[row["gift_key"]]["price"]
            await c.execute("DELETE FROM inventory WHERE id=$1", int(inv_id))
        else:
            if bet_stars < 1 or user["stars"] < bet_stars:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            stake = bet_stars
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", stake, uid)

        if target_gift and target_gift in GIFTS:
            target_val = GIFTS[target_gift]["price"]
        else:
            target_gift = None
            target_val = round(stake * target_mult, 2)

        if target_val <= stake:
            return web.json_response({"ok": False, "err": "Цель должна быть дороже ставки"})
        chance = round(min(80.0, max(1.0, (stake / target_val) * 88.0)), 2)
        roll = round(random.uniform(0, 100), 2)
        won = roll <= chance
        if won:
            if target_gift:
                await c.execute("INSERT INTO inventory (user_id, gift_key, status, created_at) VALUES ($1,$2,'owned',$3)", uid, target_gift, now)
                await add_drop(user["first_name"], GIFTS[target_gift]["name"])
            else:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", target_val, uid)
                await add_drop(user["first_name"], f"{target_val} ⭐ (Апгрейд)")
        upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "won": won, "chance": chance, "roll": roll, "stars": round(upd["stars"], 2)})


async def tick_pvp():
    now = int(time.time())
    if PVP_STATE["bets"] and len({b["uid"] for b in PVP_STATE["bets"]}) >= 2:
        if PVP_STATE["end_ts"] == 0:
            PVP_STATE["end_ts"] = now + 20
        elif now >= PVP_STATE["end_ts"]:
            total = sum(b["amount"] for b in PVP_STATE["bets"])
            prize = round(total * 0.9, 2)
            weights = [b["amount"] for b in PVP_STATE["bets"]]
            winner = random.choices(PVP_STATE["bets"], weights=weights, k=1)[0]
            async with pool.acquire() as c:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", prize, winner["uid"])
            await add_drop(winner["name"], f"{prize} ⭐ (PvP Арена)")
            PVP_STATE["last_winner"] = {"name": winner["name"], "prize": prize}
            PVP_STATE["spin_deg"] = random.randint(720, 1440)
            PVP_STATE["bets"] = []
            PVP_STATE["end_ts"] = 0


async def api_pvp_bet(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    amt = float(data.get("amount", 1))
    if amt < 1:
        return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if user["stars"] < amt:
            return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
        await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", amt, uid)
        colors = ["#ff4757", "#1e90ff", "#2ed573", "#ffa502", "#a55eea", "#ff6b81"]
        color = colors[len(PVP_STATE["bets"]) % len(colors)]
        PVP_STATE["bets"].append({"uid": uid, "name": user["first_name"], "amount": amt, "color": color})
        await tick_pvp()
        upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "pvp": PVP_STATE, "stars": round(upd["stars"], 2)})


async def api_exchange(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    direction = data.get("dir", "to_rub")
    amt = float(data.get("amount", 0))
    if amt <= 0:
        return web.json_response({"ok": False, "err": "Неверная сумма"})
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if direction == "to_rub":
            if user["stars"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            rub_add = round(amt * STARS_TO_RUB, 2)
            await c.execute("UPDATE users SET stars = stars - $1, rub = rub + $2 WHERE user_id=$3", amt, rub_add, uid)
        else:
            if user["rub"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно рублей"})
            stars_add = round(amt / STARS_TO_RUB, 2)
            await c.execute("UPDATE users SET rub = rub - $1, stars = stars + $2 WHERE user_id=$3", amt, stars_add, uid)
        upd = await c.fetchrow("SELECT stars, rub FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "stars": round(upd["stars"], 2), "rub": round(upd["rub"], 2)})


async def api_promo(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    code = (data.get("code") or "").strip().upper()
    if not code:
        return web.json_response({"ok": False, "err": "Введите код"})
    async with pool.acquire() as c:
        p = await c.fetchrow("SELECT * FROM promos WHERE code=$1", code)
        if not p or p["uses_left"] <= 0:
            return web.json_response({"ok": False, "err": "Промокод не найден или закончился"})
        used = await c.fetchrow("SELECT 1 FROM promo_uses WHERE user_id=$1 AND code=$2", uid, code)
        if used:
            return web.json_response({"ok": False, "err": "Вы уже активировали этот код"})
        await c.execute("INSERT INTO promo_uses (user_id, code) VALUES ($1,$2)", uid, code)
        await c.execute("UPDATE promos SET uses_left = uses_left - 1 WHERE code=$1", code)
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", p["reward"], uid)
        upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "reward": p["reward"], "stars": round(upd["stars"], 2)})


async def api_task_check(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    tid = int(data.get("task_id", 0))
    async with pool.acquire() as c:
        t = await c.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
        if not t:
            return web.json_response({"ok": False, "err": "Задание не найдено"})
        done = await c.fetchrow("SELECT 1 FROM user_tasks WHERE user_id=$1 AND task_id=$2", uid, tid)
        if done:
            return web.json_response({"ok": False, "err": "Уже выполнено"})
        if not await check_sub(uid, t["channel"]):
            return web.json_response({"ok": False, "err": f"Вы не подписаны на {t['channel']}"})
        await c.execute("INSERT INTO user_tasks (user_id, task_id) VALUES ($1,$2)", uid, tid)
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", t["reward"], uid)
        upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "reward": t["reward"], "stars": round(upd["stars"], 2)})


async def api_inv_action(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = int(u["id"])
    inv_id = int(data.get("inv_id", 0))
    act = data.get("action")
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT gift_key FROM inventory WHERE id=$1 AND user_id=$2 AND status='owned'", inv_id, uid)
        if not row:
            return web.json_response({"ok": False, "err": "Предмет не найден"})
        g = GIFTS[row["gift_key"]]
        if act == "sell":
            await c.execute("DELETE FROM inventory WHERE id=$1", inv_id)
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", g["price"], uid)
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})
        elif act == "withdraw":
            if g["nft"]:
                link = await bot.create_invoice_link(
                    title=f"Комиссия за вывод {g['name']}",
                    description="Оплата комиссии сети Telegram для отправки NFT подарка через @cohoctb",
                    payload=f"nftfee:{inv_id}",
                    provider_token="",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=NFT_FEE_XTR)],
                )
                return web.json_response({"ok": True, "invoice_url": link})
            await c.execute("UPDATE inventory SET status='withdrawn' WHERE id=$1", inv_id)
            uname = f"@{u.get('username')}" if u.get("username") else f"ID {uid}"
            try:
                await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД ПОДАРКА</b>\nИгрок: {uname} (<code>{uid}</code>)\nПодарок: <b>{g['name']}</b> ({g['price']} ⭐)")
            except Exception:
                pass
            return web.json_response({"ok": True, "withdrawn": True})
    return web.json_response({"ok": False})


async def api_invoice(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    amt = max(1, int(data.get("amount", 10)))
    bonus = calc_bonus(amt)
    title = f"Пополнение {amt} ⭐" + (f" (+{bonus} ⭐ бонус)" if bonus else "")
    link = await bot.create_invoice_link(
        title=title,
        description="Мгновенное пополнение баланса в StarUP",
        payload=f"topup:{amt}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=amt)],
    )
    return web.json_response({"ok": True, "invoice_url": link})


async def ton_watcher():
    url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=15"
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=10) as r:
                    res = await r.json()
            for tx in res.get("result", []):
                tx_hash = tx.get("transaction_id", {}).get("hash")
                in_msg = tx.get("in_msg", {})
                val_nano = int(in_msg.get("value", 0))
                msg = (in_msg.get("message") or "").strip()
                if tx_hash and val_nano > 0 and msg.startswith("star"):
                    uid_str = msg.replace("star", "").strip()
                    if uid_str.isdigit():
                        uid = int(uid_str)
                        ton_amt = val_nano / 1e9
                        stars_add = round(ton_amt * TON_TO_STARS, 2)
                        async with pool.acquire() as c:
                            exists = await c.fetchrow("SELECT 1 FROM ton_txs WHERE tx_hash=$1", tx_hash)
                            if not exists and stars_add > 0:
                                await c.execute("INSERT INTO ton_txs (tx_hash, user_id, amount_ton) VALUES ($1,$2,$3)", tx_hash, uid, ton_amt)
                                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", stars_add, uid)
                                try:
                                    await bot.send_message(uid, f"💎 Поступил перевод <b>{ton_amt:.3f} TON</b>! Начислено <b>+{stars_add} ⭐</b>.")
                                except Exception:
                                    pass
        except Exception:
            pass
        await asyncio.sleep(25)


async def on_startup(app: web.Application):
    await init_db()
    if BASE_URL:
        await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=WEBHOOK_SECRET, drop_pending_updates=True)
    asyncio.create_task(ton_watcher())


def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_get("/", handle_index)
    app.router.add_get("/app", handle_index)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/case", api_open_case)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/crash", api_crash)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/pvp", api_pvp_bet)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/task", api_task_check)
    app.router.add_post("/api/inv", api_inv_action)
    app.router.add_post("/api/invoice", api_invoice)

    handler = SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=WEBHOOK_SECRET)
    handler.register(app, path="/webhook")
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
