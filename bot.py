import os
import json
import time
import hmac
import hashlib
import random
import asyncio
import logging
from urllib.parse import parse_qsl
import asyncpg
import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, PreCheckoutQuery, LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.filters import Command
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
MANDATORY_CHANNEL = "@COHOCTbKANAL"
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEL_5lnA1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)
pool: asyncpg.Pool = None

ITEMS = {
    "bear": {"id": "bear", "name": "Мишка", "emoji": "🧸", "price": 15, "nft": False},
    "heart": {"id": "heart", "name": "Сердце", "emoji": "💝", "price": 15, "nft": False},
    "rose": {"id": "rose", "name": "Роза", "emoji": "🌹", "price": 25, "nft": False},
    "cake": {"id": "cake", "name": "Торт", "emoji": "🎂", "price": 50, "nft": False},
    "rocket": {"id": "rocket", "name": "Ракета", "emoji": "🚀", "price": 50, "nft": False},
    "cup": {"id": "cup", "name": "Кубок", "emoji": "🏆", "price": 100, "nft": False},
    "ring": {"id": "ring", "name": "Кольцо", "emoji": "💍", "price": 100, "nft": False},
    "diamond": {"id": "diamond", "name": "Бриллиант", "emoji": "💎", "price": 100, "nft": False},
    "lolpop": {"id": "lolpop", "name": "Lol Pop NFT", "emoji": "🍭", "price": 150, "nft": True},
    "calendar": {"id": "calendar", "name": "Desk Calendar NFT", "emoji": "📅", "price": 180, "nft": True},
    "candle": {"id": "candle", "name": "B-Day Candle NFT", "emoji": "🕯️", "price": 200, "nft": True},
    "tophat": {"id": "tophat", "name": "Top Hat NFT", "emoji": "🎩", "price": 350, "nft": True},
    "watch": {"id": "watch", "name": "Swiss Watch NFT", "emoji": "⌚", "price": 550, "nft": True},
    "signet": {"id": "signet", "name": "Signet Ring NFT", "emoji": "💍", "price": 750, "nft": True},
    "cigar": {"id": "cigar", "name": "Vintage Cigar NFT", "emoji": "🍾", "price": 1100, "nft": True},
    "cap": {"id": "cap", "name": "Durov Cap NFT", "emoji": "🧢", "price": 2500, "nft": True},
    "pepe": {"id": "pepe", "name": "Plush Pepe NFT", "emoji": "🐸", "price": 8500, "nft": True},
}

CASES = {
    "free": {"cost": 0, "curr": "stars", "pool": [("stars", 1, 55), ("stars", 2, 30), ("stars", 3, 12), ("stars", 5, 2.5), ("item", "bear", 0.5)]},
    "farm": {"cost": 1, "curr": "stars", "pool": [("stars", 0, 34), ("stars", 1, 38), ("stars", 2, 20), ("stars", 3, 6.5), ("stars", 5, 1.5)]},
    "rub_case": {"cost": 15, "curr": "rub", "pool": [("rub", 5, 45), ("rub", 15, 32), ("rub", 30, 17), ("rub", 75, 5), ("item", "bear", 1)]},
    "ton_case": {"cost": 10, "curr": "stars", "pool": [("stars", 4, 44), ("stars", 10, 30), ("item", "bear", 16), ("item", "rose", 7.5), ("item", "rocket", 2), ("item", "diamond", 0.5)]},
    "gift_box": {"cost": 15, "curr": "stars", "pool": [("stars", 5, 42), ("item", "bear", 28), ("item", "heart", 20), ("item", "rose", 8), ("item", "cake", 2)]},
    "luxury_nft": {"cost": 50, "curr": "stars", "pool": [("stars", 15, 50), ("stars", 20, 25), ("item", "cake", 15), ("item", "lolpop", 6), ("item", "calendar", 3), ("item", "tophat", 1)]},
    "durov_case": {"cost": 150, "curr": "stars", "pool": [("stars", 40, 50), ("item", "cup", 28), ("item", "watch", 14), ("item", "signet", 6), ("item", "cigar", 1.7), ("item", "cap", 0.3)]},
    "pepe_royal": {"cost": 500, "curr": "stars", "pool": [("stars", 150, 55), ("item", "watch", 25), ("item", "cigar", 14), ("item", "cap", 5.5), ("item", "pepe", 0.5)]},
}

COW_MULTS = {
    "easy": [1.22, 1.50, 1.88, 2.38, 3.05, 3.95, 5.20],
    "med": [1.38, 1.92, 2.75, 4.00, 5.90, 8.80, 13.5],
    "hard": [1.85, 3.55, 6.90, 13.5, 26.5, 52.0, 99.0],
}

pvp_round = {"id": 1, "bets": [], "end_ts": 0, "status": "waiting", "winner": None, "stop_deg": 0}
cow_sessions = {}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                stars DOUBLE PRECISION DEFAULT 0,
                rub DOUBLE PRECISION DEFAULT 0,
                ref_by BIGINT DEFAULT 0,
                last_free BIGINT DEFAULT 0,
                inventory JSONB DEFAULT '[]'::jsonb
            );
            ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name TEXT;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS stars DOUBLE PRECISION DEFAULT 0;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS rub DOUBLE PRECISION DEFAULT 0;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS ref_by BIGINT DEFAULT 0;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS last_free BIGINT DEFAULT 0;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS inventory JSONB DEFAULT '[]'::jsonb;

            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                channel TEXT UNIQUE,
                title TEXT,
                reward DOUBLE PRECISION DEFAULT 1
            );
            ALTER TABLE tasks ADD COLUMN IF NOT EXISTS channel TEXT;
            ALTER TABLE tasks ADD COLUMN IF NOT EXISTS title TEXT;
            ALTER TABLE tasks ADD COLUMN IF NOT EXISTS reward DOUBLE PRECISION DEFAULT 1;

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
                name TEXT,
                item_name TEXT,
                emoji TEXT,
                ts BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_txs (
                tx_hash TEXT PRIMARY KEY
            );
        """)
        try:
            await c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_channel ON tasks(channel);")
        except Exception:
            pass
        exists = await c.fetchval("SELECT id FROM tasks WHERE channel=$1", MANDATORY_CHANNEL)
        if not exists:
            await c.execute(
                "INSERT INTO tasks (channel, title, reward) VALUES ($1, $2, 1)",
                MANDATORY_CHANNEL, "Подписка на основной канал @COHOCTbKANAL"
            )

async def add_drop(name: str, item_name: str, emoji: str):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops (name, item_name, emoji, ts) VALUES ($1, $2, $3, $4)", name, item_name, emoji, now)
        await c.execute("DELETE FROM drops WHERE ts < $1 OR id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10)", now - 86400)

def verify_tg(init_data: str):
    if not init_data:
        return None
    parsed = dict(parse_qsl(init_data))
    hash_val = parsed.pop("hash", None)
    if not hash_val:
        return None
    data_check = chr(10).join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if calc != hash_val:
        return None
    return json.loads(parsed.get("user", "{}"))

async def check_sub(user_id: int, channel: str) -> bool:
    try:
        m = await bot.get_chat_member(channel, user_id)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False

@router.message(Command("start"))
async def cmd_start(m: Message):
    args = m.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() and int(args[1]) != m.from_user.id else 0
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT user_id FROM users WHERE user_id=$1", m.from_user.id)
        if not row:
            await c.execute(
                "INSERT INTO users (user_id, username, first_name, stars, rub, ref_by) VALUES ($1, $2, $3, 0, 0, $4)",
                m.from_user.id, m.from_user.username or "", m.from_user.first_name or "Игрок", ref_id
            )
            if ref_id:
                await c.execute("UPDATE users SET stars = stars + 1 WHERE user_id=$1", ref_id)
                try:
                    await bot.send_message(ref_id, "🎉 По твоей ссылке зашёл друг! Тебе начислено <b>+1 ⭐</b>")
                except Exception:
                    pass
    try:
        if START_STICKER and len(START_STICKER) > 10:
            await m.answer_sticker(START_STICKER)
    except Exception:
        pass
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🚀 Открыть StarUP", web_app=WebAppInfo(url=f"{RENDER_URL}/app"))
    ]])
    await m.answer(
        f"👋 Привет, <b>{m.from_user.first_name}</b>!\n\n"
        "Добро пожаловать в <b>StarUP</b> — открывай кейсы, играй в Коровку, Ракету, Апгрейд и PvP Арену, собирай Telegram NFT и выводи подарки!\n\n"
        "👇 Жми кнопку ниже, чтобы войти:",
        reply_markup=kb
    )

@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Твой Telegram ID: <code>{m.from_user.id}</code>\n👑 Админ в системе: <code>{ADMIN_ID}</code>")

@router.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет прав. Твой ID: <code>{m.from_user.id}</code>")
    parts = m.text.split()
    if len(parts) < 4:
        return await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ АКТИВАЦИИ</code>\nПример: <code>/promo RUBUP 2 50</code>")
    code = parts[1].upper()
    try:
        rew = float(parts[2])
        uses = int(parts[3])
    except ValueError:
        return await m.answer("❌ Звёзды и активации должны быть числами.")
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO promos (code, reward, uses_left) VALUES ($1, $2, $3) "
            "ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3",
            code, rew, uses
        )
    await m.answer(f"🎟 Промокод <b>{code}</b> на <b>+{rew} ⭐</b> ({uses} акт.) успешно создан!")

@router.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) < 3:
        return await m.answer("Формат: <code>/give USER_ID СУММА</code>")
    uid, amt = int(parts[1]), float(parts[2])
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Начислено <b>{amt} ⭐</b> пользователю <code>{uid}</code>")

@router.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3:
        return await m.answer("Формат: <code>/addtask @канал Описание задания</code>")
    ch, title = parts[1], parts[2]
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks (channel, title, reward) VALUES ($1, $2, 1) ON CONFLICT (channel) DO UPDATE SET title=$2", ch, title)
    await m.answer(f"✅ Задание <b>{ch}</b> (+1 ⭐) добавлено!")

@router.message(F.sticker)
async def on_sticker(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID:\n<code>{m.sticker.file_id}</code>")

@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@router.message(F.successful_payment)
async def on_paid(m: Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup_"):
        amt = int(payload.split("_")[1])
        bonus = min(10, amt // 10)
        total = amt + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", total, uid)
        msg = f"💫 Баланс пополнен на <b>+{amt} ⭐</b>" + (f" + <b>{bonus} ⭐ бонусом</b>!" if bonus > 0 else "!")
        await m.answer(msg)
    elif payload.startswith("nftfee_"):
        item_name = payload.split("_", 1)[1]
        await m.answer(
            f"✅ Комиссия <b>25 ⭐</b> за вывод <b>{item_name}</b> оплачена!\n"
            "📩 Напиши <b>@cohoctb</b> и перешли это сообщение для получения NFT."
        )
        try:
            await bot.send_message(ADMIN_ID, f"💎 <b>ОПЛАЧЕН ВЫВОД NFT!</b>\nИгрок: @{m.from_user.username} (<code>{uid}</code>)\nПодарок: <b>{item_name}</b>")
        except Exception:
            pass

async def api_state(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = u["id"]
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if not row:
            await c.execute("INSERT INTO users (user_id, username, first_name) VALUES ($1, $2, $3)", uid, u.get("username", ""), u.get("first_name", "Игрок"))
            row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        tasks = await c.fetch("SELECT id, channel, title, reward FROM tasks ORDER BY id ASC")
        done = [r["task_id"] for r in await c.fetch("SELECT task_id FROM user_tasks WHERE user_id=$1", uid)]
        refs = await c.fetchval("SELECT COUNT(*) FROM users WHERE ref_by=$1", uid)
        drops = await c.fetch("SELECT name, item_name, emoji, ts FROM drops ORDER BY id DESC LIMIT 10")
    inv = json.loads(row["inventory"]) if isinstance(row["inventory"], str) else (row["inventory"] or [])
    return web.json_response({
        "ok": True,
        "user": {
            "id": uid,
            "name": row["first_name"],
            "stars": round(row["stars"], 2),
            "rub": round(row["rub"], 2),
            "last_free": row["last_free"],
            "inventory": inv,
            "refs": refs
        },
        "tasks": [{"id": t["id"], "channel": t["channel"], "title": t["title"], "reward": t["reward"], "done": t["id"] in done} for t in tasks],
        "drops": [{"name": d["name"], "item": d["item_name"], "emoji": d["emoji"], "ts": d["ts"]} for d in drops],
        "pvp": pvp_round,
        "items": ITEMS,
        "ton_wallet": TON_WALLET
    })

async def api_open_case(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"})
    uid = u["id"]
    cid = data.get("case_id", "farm")
    cfg = CASES.get(cid)
    if not cfg:
        return web.json_response({"ok": False, "err": "Кейс не найден"})
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        now = int(time.time())
        if cid == "free":
            if not await check_sub(uid, MANDATORY_CHANNEL):
                return web.json_response({"ok": False, "err": f"Подпишись на {MANDATORY_CHANNEL} для бесплатного кейса!"})
            if now - row["last_free"] < 86400:
                return web.json_response({"ok": False, "err": "Бесплатный кейс доступен раз в 24 часа!"})
            await c.execute("UPDATE users SET last_free=$1 WHERE user_id=$2", now, uid)
        else:
            col = "stars" if cfg["curr"] == "stars" else "rub"
            if row[col] < cfg["cost"]:
                return web.json_response({"ok": False, "err": "Недостаточно средств на балансе!"})
            await c.execute(f"UPDATE users SET {col} = {col} - $1 WHERE user_id=$2", cfg["cost"], uid)

        weights = [x[2] for x in cfg["pool"]]
        pick = random.choices(cfg["pool"], weights=weights, k=1)[0]
        inv = json.loads(row["inventory"]) if isinstance(row["inventory"], str) else (row["inventory"] or [])
        res_obj = {}
        if pick[0] == "stars":
            amt = pick[1]
            if amt > 0:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", amt, uid)
                await add_drop(row["first_name"], f"{amt} ⭐", "⭐")
            res_obj = {"type": "stars", "val": amt, "name": f"{amt} ⭐", "emoji": "⭐"}
        elif pick[0] == "rub":
            amt = pick[1]
            await c.execute("UPDATE users SET rub = rub + $1 WHERE user_id=$2", amt, uid)
            await add_drop(row["first_name"], f"{amt} ₽", "💵")
            res_obj = {"type": "rub", "val": amt, "name": f"{amt} ₽", "emoji": "💵"}
        else:
            it = ITEMS[pick[1]]
            inv.append({"uid": f"{now}_{random.randint(100,999)}", "item_id": it["id"]})
            await c.execute("UPDATE users SET inventory=$1::jsonb WHERE user_id=$2", json.dumps(inv), uid)
            await add_drop(row["first_name"], it["name"], it["emoji"])
            res_obj = {"type": "item", "item": it, "name": it["name"], "emoji": it["emoji"]}
    return web.json_response({"ok": True, "win": res_obj})

async def api_exchange(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    direction = data.get("dir", "s2r")
    amt = float(data.get("amount", 0))
    if amt <= 0:
        return web.json_response({"ok": False, "err": "Введите сумму"})
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT stars, rub FROM users WHERE user_id=$1", uid)
        if direction == "s2r":
            if row["stars"] < amt:
                return web.json_response({"ok": False, "err": "Мало звёзд"})
            got = round(amt * 1.5, 2)
            await c.execute("UPDATE users SET stars = stars - $1, rub = rub + $2 WHERE user_id=$3", amt, got, uid)
        else:
            if row["rub"] < amt:
                return web.json_response({"ok": False, "err": "Мало рублей"})
            got = round(amt / 1.5, 2)
            await c.execute("UPDATE users SET rub = rub - $1, stars = stars + $2 WHERE user_id=$3", amt, got, uid)
    return web.json_response({"ok": True})

async def api_promo(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    code = str(data.get("code", "")).strip().upper()
    async with pool.acquire() as c:
        p = await c.fetchrow("SELECT * FROM promos WHERE code=$1", code)
        if not p or p["uses_left"] <= 0:
            return web.json_response({"ok": False, "err": "Промокод не найден или закончился"})
        used = await c.fetchval("SELECT 1 FROM promo_uses WHERE user_id=$1 AND code=$2", uid, code)
        if used:
            return web.json_response({"ok": False, "err": "Ты уже активировал этот код"})
        await c.execute("INSERT INTO promo_uses (user_id, code) VALUES ($1, $2)", uid, code)
        await c.execute("UPDATE promos SET uses_left = uses_left - 1 WHERE code=$1", code)
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", p["reward"], uid)
    return web.json_response({"ok": True, "reward": p["reward"]})

async def api_check_task(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    tid = int(data.get("task_id", 0))
    async with pool.acquire() as c:
        t = await c.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
        if not t:
            return web.json_response({"ok": False, "err": "Задание не найдено"})
        done = await c.fetchval("SELECT 1 FROM user_tasks WHERE user_id=$1 AND task_id=$2", uid, tid)
        if done:
            return web.json_response({"ok": False, "err": "Уже выполнено"})
        if not await check_sub(uid, t["channel"]):
            return web.json_response({"ok": False, "err": f"Сначала подпишись на {t['channel']}"})
        await c.execute("INSERT INTO user_tasks (user_id, task_id) VALUES ($1, $2)", uid, tid)
        await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", t["reward"], uid)
    return web.json_response({"ok": True, "reward": t["reward"]})

async def api_upgrade(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    bet_stars = float(data.get("bet_stars", 0))
    inv_uid = data.get("inv_uid", "")
    target_item = data.get("target_item", "")
    target_mult = float(data.get("target_mult", 2.0))
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT first_name, stars, inventory FROM users WHERE user_id=$1", uid)
        inv = json.loads(row["inventory"]) if isinstance(row["inventory"], str) else (row["inventory"] or [])
        bet_val = 0.0
        if inv_uid:
            found = next((x for x in inv if x["uid"] == inv_uid), None)
            if not found:
                return web.json_response({"ok": False, "err": "Предмет не найден"})
            bet_val = float(ITEMS[found["item_id"]]["price"])
            inv = [x for x in inv if x["uid"] != inv_uid]
            await c.execute("UPDATE users SET inventory=$1::jsonb WHERE user_id=$2", json.dumps(inv), uid)
        else:
            if bet_stars < 1 or row["stars"] < bet_stars:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            bet_val = bet_stars
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet_val, uid)

        if target_item and target_item in ITEMS:
            t_obj = ITEMS[target_item]
            win_val = float(t_obj["price"])
            if win_val <= bet_val:
                return web.json_response({"ok": False, "err": "Цель должна быть дороже ставки"})
            chance = min(82.0, max(1.0, round((bet_val / win_val) * 88.0, 2)))
        else:
            win_val = round(bet_val * target_mult, 2)
            chance = min(82.0, max(2.0, round(88.0 / target_mult, 2)))

        roll = random.uniform(0, 100)
        won = roll <= chance
        if won:
            if target_item and target_item in ITEMS:
                t_obj = ITEMS[target_item]
                inv.append({"uid": f"{int(time.time())}_{random.randint(100,999)}", "item_id": t_obj["id"]})
                await c.execute("UPDATE users SET inventory=$1::jsonb WHERE user_id=$2", json.dumps(inv), uid)
                await add_drop(row["first_name"], t_obj["name"], t_obj["emoji"])
            else:
                await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win_val, uid)
                await add_drop(row["first_name"], f"{win_val} ⭐ (Апгрейд)", "⚡")
        stop_deg = (roll / 100.0) * 360.0
    return web.json_response({"ok": True, "won": won, "chance": chance, "stop_deg": stop_deg, "win_val": win_val})

async def api_cow(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = data.get("action", "start")
    if act == "start":
        bet = float(data.get("bet", 1))
        diff = data.get("diff", "easy")
        if diff not in COW_MULTS or bet < 1:
            return web.json_response({"ok": False, "err": "Неверная ставка"})
        async with pool.acquire() as c:
            st = await c.fetchval("SELECT stars FROM users WHERE user_id=$1", uid)
            if st < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet, uid)
        cow_sessions[uid] = {"bet": bet, "diff": diff, "step": 0}
        return web.json_response({"ok": True, "step": 0, "mult": 1.0})
    elif act == "step":
        sess = cow_sessions.get(uid)
        if not sess:
            return web.json_response({"ok": False, "err": "Сначала начни игру"})
        probs = {"easy": 0.74, "med": 0.62, "hard": 0.46}
        if random.random() <= probs[sess["diff"]]:
            sess["step"] += 1
            mult = COW_MULTS[sess["diff"]][sess["step"] - 1]
            if sess["step"] >= 7:
                win = round(sess["bet"] * mult, 2)
                del cow_sessions[uid]
                async with pool.acquire() as c:
                    fn = await c.fetchval("SELECT first_name FROM users WHERE user_id=$1", uid)
                    await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win, uid)
                    await add_drop(fn, f"{win} ⭐ (Коровка)", "🐮")
                return web.json_response({"ok": True, "status": "finished", "step": 7, "mult": mult, "win": win})
            return web.json_response({"ok": True, "status": "alive", "step": sess["step"], "mult": mult})
        else:
            del cow_sessions[uid]
            return web.json_response({"ok": True, "status": "hit"})
    elif act == "cashout":
        sess = cow_sessions.pop(uid, None)
        if not sess or sess["step"] == 0:
            return web.json_response({"ok": False, "err": "Сделай хотя бы 1 шаг"})
        mult = COW_MULTS[sess["diff"]][sess["step"] - 1]
        win = round(sess["bet"] * mult, 2)
        async with pool.acquire() as c:
            fn = await c.fetchval("SELECT first_name FROM users WHERE user_id=$1", uid)
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win, uid)
            await add_drop(fn, f"{win} ⭐ (Коровка)", "🐮")
        return web.json_response({"ok": True, "win": win})

async def api_crash(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = data.get("action", "bet")
    if act == "bet":
        bet = float(data.get("bet", 1))
        if bet < 1:
            return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
        async with pool.acquire() as c:
            st = await c.fetchval("SELECT stars FROM users WHERE user_id=$1", uid)
            if st < bet:
                return web.json_response({"ok": False, "err": "Мало звёзд"})
            await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet, uid)
        r = random.random()
        crash_at = 1.00 if r < 0.08 else round(max(1.05, min(25.0, 0.92 / (1.0 - r))), 2)
        return web.json_response({"ok": True, "crash_at": crash_at})
    elif act == "win":
        bet = float(data.get("bet", 1))
        mult = float(data.get("mult", 1.1))
        win = round(bet * mult, 2)
        async with pool.acquire() as c:
            fn = await c.fetchval("SELECT first_name FROM users WHERE user_id=$1", uid)
            await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", win, uid)
            await add_drop(fn, f"{win} ⭐ (Ракета x{mult})", "🚀")
        return web.json_response({"ok": True, "win": win})

async def api_pvp_join(request):
    global pvp_round
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    bet = float(data.get("bet", 2))
    if bet < 1 or pvp_round["status"] == "spinning":
        return web.json_response({"ok": False, "err": "Подожди следующий раунд"})
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT first_name, stars FROM users WHERE user_id=$1", uid)
        if row["stars"] < bet:
            return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
        await c.execute("UPDATE users SET stars = stars - $1 WHERE user_id=$2", bet, uid)
    existing = next((b for b in pvp_round["bets"] if b["uid"] == uid), None)
    if existing:
        existing["amount"] += bet
    else:
        colors = ["#ff4757", "#1e90ff", "#2ed573", "#ffa502", "#a55eea", "#ff6b81"]
        pvp_round["bets"].append({"uid": uid, "name": row["first_name"], "amount": bet, "color": colors[len(pvp_round["bets"]) % len(colors)]})
    if len(pvp_round["bets"]) >= 2 and pvp_round["status"] == "waiting":
        pvp_round["status"] = "countdown"
        pvp_round["end_ts"] = int(time.time()) + 15
    return web.json_response({"ok": True, "pvp": pvp_round})

async def api_inv_action(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    inv_uid = data.get("inv_uid", "")
    act = data.get("action", "sell")
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT username, first_name, inventory FROM users WHERE user_id=$1", uid)
        inv = json.loads(row["inventory"]) if isinstance(row["inventory"], str) else (row["inventory"] or [])
        found = next((x for x in inv if x["uid"] == inv_uid), None)
        if not found:
            return web.json_response({"ok": False, "err": "Подарок не найден"})
        it = ITEMS[found["item_id"]]
        inv = [x for x in inv if x["uid"] != inv_uid]
        if act == "sell":
            await c.execute("UPDATE users SET stars = stars + $1, inventory=$2::jsonb WHERE user_id=$3", it["price"], json.dumps(inv), uid)
            return web.json_response({"ok": True, "sold": it["price"]})
        elif act == "withdraw":
            if it["nft"]:
                link = await bot.create_invoice_link(
                    title=f"Комиссия за вывод {it['name']}",
                    description="Оплата комиссии 25 Stars за отправку NFT подарка",
                    payload=f"nftfee_{it['name']}",
                    provider_token="",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=25)]
                )
                await c.execute("UPDATE users SET inventory=$1::jsonb WHERE user_id=$2", json.dumps(inv), uid)
                return web.json_response({"ok": True, "need_fee": True, "invoice_url": link})
            await c.execute("UPDATE users SET inventory=$1::jsonb WHERE user_id=$2", json.dumps(inv), uid)
            try:
                await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД ПОДАРКА!</b>\nИгрок: @{row['username']} (<code>{uid}</code>)\nПодарок: {it['emoji']} <b>{it['name']}</b>")
            except Exception:
                pass
            return web.json_response({"ok": True, "need_fee": False})

async def api_invoice(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    amt = max(1, int(data.get("amount", 10)))
    bonus = min(10, amt // 10)
    link = await bot.create_invoice_link(
        title=f"Пополнение на {amt} ⭐" + (f" (+{bonus} ⭐ бонус)" if bonus else ""),
        description="Пополнение баланса StarUP",
        payload=f"topup_{amt}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{amt} Stars", amount=amt)]
    )
    return web.json_response({"ok": True, "invoice_url": link})

async def pvp_watcher():
    global pvp_round
    while True:
        await asyncio.sleep(1)
        now = int(time.time())
        if pvp_round["status"] == "countdown" and now >= pvp_round["end_ts"]:
            pvp_round["status"] = "spinning"
            total = sum(b["amount"] for b in pvp_round["bets"])
            pick = random.uniform(0, total)
            acc = 0.0
            winner = pvp_round["bets"][0]
            start_deg = 0.0
            for b in pvp_round["bets"]:
                span = (b["amount"] / total) * 360.0
                if acc <= pick <= acc + span:
                    winner = b
                    pvp_round["stop_deg"] = round(start_deg + span * 0.5, 1)
                    break
                acc += span
                start_deg += span
            prize = round(total * 0.9, 2)
            pvp_round["winner"] = {"name": winner["name"], "prize": prize}
            if pool:
                async with pool.acquire() as c:
                    await c.execute("UPDATE users SET stars = stars + $1 WHERE user_id=$2", prize, winner["uid"])
                    await add_drop(winner["name"], f"{prize} ⭐ (PvP Арена)", "⚔️")
            await asyncio.sleep(6)
            pvp_round = {"id": pvp_round["id"] + 1, "bets": [], "end_ts": 0, "status": "waiting", "winner": None, "stop_deg": 0}

async def serve_app(request):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(request):
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        return web.Response(status=403)
    data = await request.json()
    await dp.feed_webhook_update(bot, data)
    return web.Response(text="ok")

async def on_startup(app):
    await init_db()
    if RENDER_URL:
        await bot.set_webhook(f"{RENDER_URL}/webhook", secret_token=WEBHOOK_SECRET)
    asyncio.create_task(pvp_watcher())

def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_get("/app", serve_app)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/check_task", api_check_task)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/crash", api_crash)
    app.router.add_post("/api/pvp_join", api_pvp_join)
    app.router.add_post("/api/inv_action", api_inv_action)
    app.router.add_post("/api/invoice", api_invoice)
    port = int(os.getenv("PORT", "8080"))
    web.run_app(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
