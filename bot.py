import os, json, hmac, hashlib, secrets, asyncio, random, time
from urllib.parse import parse_qsl
import asyncpg, aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret").strip()
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_RATE = 50
RUB_RATE = 1.5
MAIN_CHANNEL = "@COHOCTbKANAL"
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEMY25mX9b8qW5f7z6y5x4w3v2u1t0s9r8q7p6o5n4m3l2k1j0")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)
pool = None

ITEMS = {
    "bear": {"name": "Мишка", "emoji": "🧸", "price": 15, "nft": False},
    "heart": {"name": "Сердце", "emoji": "💝", "price": 15, "nft": False},
    "rose": {"name": "Роза", "emoji": "🌹", "price": 25, "nft": False},
    "gift": {"name": "Подарок", "emoji": "🎁", "price": 25, "nft": False},
    "cake": {"name": "Торт", "emoji": "🎂", "price": 50, "nft": False},
    "rocket": {"name": "Ракета", "emoji": "🚀", "price": 50, "nft": False},
    "trophy": {"name": "Кубок", "emoji": "🏆", "price": 100, "nft": False},
    "ring": {"name": "Кольцо", "emoji": "💍", "price": 100, "nft": False},
    "diamond": {"name": "Бриллиант", "emoji": "💎", "price": 100, "nft": False},
    "lolpop": {"name": "Lol Pop NFT", "emoji": "🍭", "price": 150, "nft": True},
    "calendar": {"name": "Desk Calendar NFT", "emoji": "📅", "price": 180, "nft": True},
    "candle": {"name": "B-Day Candle NFT", "emoji": "🍬", "price": 200, "nft": True},
    "tophat": {"name": "Top Hat NFT", "emoji": "🎩", "price": 350, "nft": True},
    "watch": {"name": "Swiss Watch NFT", "emoji": "⌚", "price": 550, "nft": True},
    "signet": {"name": "Signet Ring NFT", "emoji": "💍", "price": 750, "nft": True},
    "cigar": {"name": "Vintage Cigar NFT", "emoji": "🍾", "price": 1100, "nft": True},
    "cap": {"name": "Durov Cap NFT", "emoji": "🧢", "price": 2500, "nft": True},
    "pepe": {"name": "Plush Pepe NFT", "emoji": "🐸", "price": 8500, "nft": True}
}

CASES = {
    "free": {"cost": 0, "curr": "stars", "sub": True, "pool": [
        {"t": "stars", "v": 1, "w": 60, "l": "1 ⭐", "e": "⭐"},
        {"t": "stars", "v": 2, "w": 25, "l": "2 ⭐", "e": "⭐"},
        {"t": "stars", "v": 5, "w": 12, "l": "5 ⭐", "e": "🌟"},
        {"t": "item", "k": "bear", "w": 3, "l": "Мишка", "e": "🧸"}
    ]},
    "farm": {"cost": 1, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 0, "w": 34, "l": "0 ⭐", "e": "💨"},
        {"t": "stars", "v": 1, "w": 40, "l": "1 ⭐", "e": "⭐"},
        {"t": "stars", "v": 2, "w": 18, "l": "2 ⭐", "e": "🌟"},
        {"t": "stars", "v": 3, "w": 6, "l": "3 ⭐", "e": "🔥"},
        {"t": "stars", "v": 5, "w": 2, "l": "5 ⭐", "e": "💎"}
    ]},
    "rub": {"cost": 15, "curr": "rub", "sub": False, "pool": [
        {"t": "rub", "v": 5, "w": 45, "l": "5 ₽", "e": "💵"},
        {"t": "rub", "v": 15, "w": 32, "l": "15 ₽", "e": "💸"},
        {"t": "rub", "v": 30, "w": 15, "l": "30 ₽", "e": "💰"},
        {"t": "item", "k": "bear", "w": 6, "l": "Мишка", "e": "🧸"},
        {"t": "rub", "v": 75, "w": 2, "l": "75 ₽", "e": "👑"}
    ]},
    "ton": {"cost": 10, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 4, "w": 44, "l": "4 ⭐", "e": "⭐"},
        {"t": "stars", "v": 10, "w": 30, "l": "10 ⭐", "e": "💠"},
        {"t": "item", "k": "bear", "w": 16, "l": "Мишка", "e": "🧸"},
        {"t": "item", "k": "rose", "w": 7, "l": "Роза", "e": "🌹"},
        {"t": "item", "k": "rocket", "w": 2, "l": "Ракета", "e": "🚀"},
        {"t": "item", "k": "diamond", "w": 1, "l": "Бриллиант", "e": "💎"}
    ]},
    "gift": {"cost": 15, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 5, "w": 40, "l": "5 ⭐", "e": "⭐"},
        {"t": "item", "k": "bear", "w": 30, "l": "Мишка", "e": "🧸"},
        {"t": "item", "k": "heart", "w": 15, "l": "Сердце", "e": "💝"},
        {"t": "item", "k": "rose", "w": 10, "l": "Роза", "e": "🌹"},
        {"t": "item", "k": "cake", "w": 4, "l": "Торт", "e": "🎂"},
        {"t": "item", "k": "trophy", "w": 1, "l": "Кубок", "e": "🏆"}
    ]},
    "nft": {"cost": 50, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 15, "w": 60, "l": "15 ⭐", "e": "⭐"},
        {"t": "stars", "v": 20, "w": 30, "l": "20 ⭐", "e": "🌟"},
        {"t": "item", "k": "lolpop", "w": 5, "l": "Lol Pop NFT", "e": "🍭"},
        {"t": "item", "k": "calendar", "w": 3, "l": "Desk Calendar NFT", "e": "📅"},
        {"t": "item", "k": "candle", "w": 2, "l": "B-Day Candle NFT", "e": "🍬"}
    ]},
    "durov": {"cost": 150, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 45, "w": 55, "l": "45 ⭐", "e": "⭐"},
        {"t": "item", "k": "trophy", "w": 25, "l": "Кубок", "e": "🏆"},
        {"t": "item", "k": "tophat", "w": 12, "l": "Top Hat NFT", "e": "🎩"},
        {"t": "item", "k": "watch", "w": 6, "l": "Swiss Watch NFT", "e": "⌚"},
        {"t": "item", "k": "cap", "w": 2, "l": "Durov Cap NFT", "e": "🧢"}
    ]},
    "pepe": {"cost": 500, "curr": "stars", "sub": False, "pool": [
        {"t": "stars", "v": 150, "w": 55, "l": "150 ⭐", "e": "⭐"},
        {"t": "item", "k": "watch", "w": 25, "l": "Swiss Watch NFT", "e": "⌚"},
        {"t": "item", "k": "signet", "w": 12, "l": "Signet Ring NFT", "e": "💍"},
        {"t": "item", "k": "cigar", "w": 6, "l": "Vintage Cigar NFT", "e": "🍾"},
        {"t": "item", "k": "pepe", "w": 2, "l": "Plush Pepe NFT", "e": "🐸"}
    ]}
}

ADVENT_REWARDS = [
    {"d": 1, "t": "stars", "v": 1, "l": "1 ⭐"},
    {"d": 2, "t": "rub", "v": 3, "l": "3 ₽"},
    {"d": 3, "t": "stars", "v": 2, "l": "2 ⭐"},
    {"d": 4, "t": "rub", "v": 5, "l": "5 ₽"},
    {"d": 5, "t": "stars", "v": 3, "l": "3 ⭐"},
    {"d": 6, "t": "rub", "v": 8, "l": "8 ₽"},
    {"d": 7, "t": "stars", "v": 5, "l": "5 ⭐"},
    {"d": 8, "t": "rub", "v": 10, "l": "10 ₽"},
    {"d": 9, "t": "stars", "v": 4, "l": "4 ⭐"},
    {"d": 10, "t": "rub", "v": 15, "l": "15 ₽"},
    {"d": 11, "t": "stars", "v": 6, "l": "6 ⭐"},
    {"d": 12, "t": "rub", "v": 20, "l": "20 ₽"},
    {"d": 13, "t": "stars", "v": 8, "l": "8 ⭐"},
    {"d": 14, "t": "item", "k": "bear", "l": "🧸 Мишка"}
]

COW_LEVELS = {
    "easy": {"lanes": 4, "mults": [1.22, 1.52, 1.92, 2.45, 3.10, 4.00]},
    "med": {"lanes": 3, "mults": [1.38, 1.95, 2.75, 3.90, 5.50, 7.80]},
    "hard": {"lanes": 2, "mults": [1.85, 3.45, 6.40, 11.8, 22.0, 40.0]}
}

pvp_state = {"players": [], "end_ts": 0, "status": "wait", "last_win": None}
cow_sessions = {}
crash_sessions = {}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance DOUBLE PRECISION DEFAULT 0,
                rub DOUBLE PRECISION DEFAULT 0,
                ref_by BIGINT,
                refs_count INT DEFAULT 0,
                last_free BIGINT DEFAULT 0,
                advent_day INT DEFAULT 0,
                last_advent BIGINT DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS inventory (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                item_key TEXT,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT,
                channel TEXT,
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
            CREATE TABLE IF NOT EXISTS user_promos (
                user_id BIGINT,
                code TEXT,
                PRIMARY KEY (user_id, code)
            );
            CREATE TABLE IF NOT EXISTS drops (
                id SERIAL PRIMARY KEY,
                user_name TEXT,
                prize TEXT,
                created_at BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_txs (
                tx_hash TEXT PRIMARY KEY
            );
        """)
        cnt = await c.fetchval("SELECT COUNT(*) FROM tasks WHERE channel=$1", MAIN_CHANNEL)
        if cnt == 0:
            await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1, $2, 1)", "Подписка на @COHOCTbKANAL", MAIN_CHANNEL)

async def ensure_user(uid, uname="", fname="", ref=None):
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if not row:
            await c.execute("INSERT INTO users (user_id, username, first_name, ref_by) VALUES ($1, $2, $3, $4)", uid, uname or "", fname or "Игрок", ref)
            if ref and ref != uid:
                await c.execute("UPDATE users SET balance=balance+1, refs_count=refs_count+1 WHERE user_id=$1", ref)

async def add_drop(name, prize):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops (user_name, prize, created_at) VALUES ($1, $2, $3)", name or "Игрок", prize, now)
        await c.execute("DELETE FROM drops WHERE id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10) OR created_at < $1", now - 86400)

async def check_sub(uid, ch):
    try:
        m = await bot.get_chat_member(ch, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False

def verify_tg(init_data):
    if not init_data:
        return None
    try:
        vals = dict(parse_qsl(init_data, strict_parsing=True))
        h = vals.pop("hash", "")
        check_str = chr(10).join(f"{k}={v}" for k, v in sorted(vals.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check_str.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(calc, h):
            return json.loads(vals.get("user", "{}"))
    except Exception:
        pass
    return None

@router.message(CommandStart())
async def cmd_start(m: Message):
    parts = (m.text or "").split()
    ref = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    await ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name, ref)
    if START_STICKER:
        try:
            await m.answer_sticker(START_STICKER)
        except Exception:
            pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=f"{RENDER_EXTERNAL_URL}/app"))],
        [InlineKeyboardButton(text="📢 Канал @COHOCTbKANAL", url="https://t.me/COHOCTbKANAL")]
    ])
    msg = (
        f"👋 Привет, <b>{m.from_user.first_name}</b>!" + chr(10) + chr(10)
        + "🎁 Открывай кейсы, играй в Коровку, Ракету, Апгрейд и PvP Арену!" + chr(10)
        + "💎 Вывод подарков и NFT через <b>@cohoctb</b>"
    )
    await m.answer(msg, reply_markup=kb)

@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Твой ID: <code>{m.from_user.id}</code>" + chr(10) + f"👑 Админ ID: <code>{ADMIN_ID}</code>")

@router.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        await m.answer(f"⛔ Нет доступа. Твой ID: <code>{m.from_user.id}</code>")
        return
    parts = (m.text or "").split()
    if len(parts) < 4:
        await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ КОЛИЧЕСТВО</code>" + chr(10) + "Пример: <code>/promo RUBUP 2 50</code>")
        return
    code = parts[1].upper()
    try:
        rew = float(parts[2])
        uses = int(parts[3])
    except Exception:
        await m.answer("Ошибка: награда и количество должны быть числами.")
        return
    async with pool.acquire() as c:
        await c.execute("INSERT INTO promos (code, reward, uses_left) VALUES ($1, $2, $3) ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3", code, rew, uses)
    await m.answer(f"🎟 Промокод <b>{code}</b> создан!" + chr(10) + f"💰 Награда: <b>{rew} ⭐</b> | Активаций: <b>{uses}</b>")

@router.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) < 3:
        await m.answer("Формат: <code>/give USER_ID СУММА</code>")
        return
    uid, amt = int(parts[1]), float(parts[2])
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Начислено <b>{amt} ⭐</b> пользователю <code>{uid}</code>")

@router.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 4:
        await m.answer("Формат: <code>/addtask @канал НАГРАДА Название</code>")
        return
    ch, rew, title = parts[1], float(parts[2]), parts[3]
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1, $2, $3)", title, ch, rew)
    await m.answer(f"✅ Задание <b>{title}</b> ({ch}, +{rew} ⭐) добавлено!")

@router.message(F.sticker)
async def cmd_sticker(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID: <code>{m.sticker.file_id}</code>")

@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@router.message(F.successful_payment)
async def on_payment(m: Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup_"):
        stars = int(payload.split("_")[1])
        bonus = min(10, stars // 10) if stars >= 10 else 0
        total = stars + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", total, uid)
        b_txt = f" (+{bonus} ⭐ бонус)" if bonus > 0 else ""
        await m.answer(f"✅ Пополнение успешно! Зачислено <b>{total} ⭐</b>{b_txt}")
    elif payload.startswith("nftfee_"):
        inv_id = int(payload.split("_")[1])
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE inventory SET status='withdrawn' WHERE id=$1 AND user_id=$2 AND status='active' RETURNING item_key", inv_id, uid)
        if row:
            it = ITEMS.get(row["item_key"], {"name": "NFT", "emoji": "💎"})
            await m.answer(f"✅ Комиссия оплачена! Заявка на вывод <b>{it['emoji']} {it['name']}</b> создана." + chr(10) + "Напишите <b>@cohoctb</b> для получения.")
            try:
                await bot.send_message(ADMIN_ID, f"💎 <b>ЗАЯВКА НА ВЫВОД NFT</b>" + chr(10) + f"Игрок: {m.from_user.full_name} (<code>{uid}</code>, @{m.from_user.username})" + chr(10) + f"Предмет: {it['emoji']} {it['name']}")
            except Exception:
                pass

async def api_state(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=403)
    uid = u["id"]
    await ensure_user(uid, u.get("username", ""), u.get("first_name", "Игрок"))
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        inv_rows = await c.fetch("SELECT id, item_key FROM inventory WHERE user_id=$1 AND status='active' ORDER BY id DESC", uid)
        tasks_rows = await c.fetch("SELECT t.id, t.title, t.channel, t.reward, (ut.user_id IS NOT NULL) AS done FROM tasks t LEFT JOIN user_tasks ut ON t.id=ut.task_id AND ut.user_id=$1", uid)
        drops_rows = await c.fetch("SELECT user_name, prize FROM drops ORDER BY id DESC LIMIT 10")
    inv = [{"id": r["id"], "key": r["item_key"], **ITEMS[r["item_key"]]} for r in inv_rows if r["item_key"] in ITEMS]
    tasks = [{"id": r["id"], "title": r["title"], "channel": r["channel"], "reward": r["reward"], "done": r["done"]} for r in tasks_rows]
    drops = [{"user": r["user_name"], "prize": r["prize"]} for r in drops_rows]
    now = int(time.time())
    free_cd = max(0, 86400 - (now - usr["last_free"]))
    adv_cd = max(0, 86400 - (now - usr["last_advent"]))
    return web.json_response({
        "ok": True,
        "user": {
            "id": uid,
            "name": usr["first_name"],
            "balance": round(usr["balance"], 2),
            "rub": round(usr["rub"], 2),
            "refs": usr["refs_count"],
            "free_cd": free_cd,
            "advent_day": usr["advent_day"],
            "advent_cd": adv_cd,
            "memo": f"star{uid}",
            "wallet": TON_WALLET
        },
        "inv": inv,
        "tasks": tasks,
        "drops": drops,
        "items": ITEMS,
        "advent": ADVENT_REWARDS,
        "pvp": pvp_state
    })

async def api_case(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    cid = data.get("case_id", "farm")
    cs = CASES.get(cid)
    if not cs:
        return web.json_response({"ok": False, "err": "Кейс не найден"})
    now = int(time.time())
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if cid == "free":
            if now - usr["last_free"] < 86400:
                return web.json_response({"ok": False, "err": "Бесплатный кейс доступен раз в 24ч"})
            if not await check_sub(uid, MAIN_CHANNEL):
                return web.json_response({"ok": False, "err": f"Подпишитесь на {MAIN_CHANNEL}"})
            await c.execute("UPDATE users SET last_free=$1 WHERE user_id=$2", now, uid)
        else:
            col = "balance" if cs["curr"] == "stars" else "rub"
            if usr[col] < cs["cost"]:
                return web.json_response({"ok": False, "err": "Недостаточно средств"})
            await c.execute(f"UPDATE users SET {col}={col}-$1 WHERE user_id=$2", cs["cost"], uid)
        weights = [x["w"] for x in cs["pool"]]
        win = random.choices(cs["pool"], weights=weights, k=1)[0]
        if win["t"] == "stars" and win["v"] > 0:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win["v"], uid)
        elif win["t"] == "rub" and win["v"] > 0:
            await c.execute("UPDATE users SET rub=rub+$1 WHERE user_id=$2", win["v"], uid)
        elif win["t"] == "item":
            await c.execute("INSERT INTO inventory (user_id, item_key) VALUES ($1, $2)", uid, win["k"])
    if win.get("v", 1) > 0:
        await add_drop(u.get("first_name", "Игрок"), f"{win['e']} {win['l']}")
    return web.json_response({"ok": True, "win": win})

async def api_upgrade(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    bet_type = data.get("bet_type", "stars")
    bet_val = float(data.get("bet_val", 0))
    inv_id = data.get("inv_id")
    target_type = data.get("target_type", "mult")
    target_val = data.get("target_val", 2)
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if bet_type == "item":
            row = await c.fetchrow("SELECT item_key FROM inventory WHERE id=$1 AND user_id=$2 AND status='active'", int(inv_id), uid)
            if not row or row["item_key"] not in ITEMS:
                return web.json_response({"ok": False, "err": "Предмет не найден"})
            bet_val = ITEMS[row["item_key"]]["price"]
            await c.execute("UPDATE inventory SET status='used' WHERE id=$1", int(inv_id))
        else:
            if bet_val < 1 or usr["balance"] < bet_val:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet_val, uid)
        if target_type == "item":
            t_item = ITEMS.get(str(target_val))
            if not t_item or t_item["price"] <= bet_val:
                return web.json_response({"ok": False, "err": "Выберите более дорогой предмет"})
            win_sum = t_item["price"]
        else:
            mult = float(target_val)
            if mult < 1.2:
                return web.json_response({"ok": False, "err": "Мин. множитель x1.2"})
            win_sum = round(bet_val * mult, 2)
        chance = min(85.0, max(1.0, round((bet_val / win_sum) * 88.0, 2)))
        roll = round(random.uniform(0.01, 100.0), 2)
        won = roll <= chance
        if won:
            if target_type == "item":
                await c.execute("INSERT INTO inventory (user_id, item_key) VALUES ($1, $2)", uid, str(target_val))
                await add_drop(u.get("first_name", "Игрок"), f"{t_item['emoji']} {t_item['name']}")
            else:
                await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_sum, uid)
                await add_drop(u.get("first_name", "Игрок"), f"{win_sum} ⭐ (Апгрейд)")
    return web.json_response({"ok": True, "won": won, "chance": chance, "roll": roll})

async def api_cow(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = data.get("action", "start")
    if act == "start":
        bet = float(data.get("bet", 1))
        diff = data.get("diff", "easy")
        if diff not in COW_LEVELS or bet < 1:
            return web.json_response({"ok": False, "err": "Неверная ставка"})
        async with pool.acquire() as c:
            usr = await c.fetchrow("SELECT balance FROM users WHERE user_id=$1", uid)
            if usr["balance"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
        cow_sessions[uid] = {"bet": bet, "diff": diff, "step": 0}
        return web.json_response({"ok": True, "step": 0, "mult": 1.0})
    sess = cow_sessions.get(uid)
    if not sess:
        return web.json_response({"ok": False, "err": "Нет активной игры"})
    cfg = COW_LEVELS[sess["diff"]]
    if act == "step":
        lane = int(data.get("lane", 0))
        car_lane = random.randint(0, cfg["lanes"] - 1)
        if lane == car_lane:
            cow_sessions.pop(uid, None)
            return web.json_response({"ok": True, "crash": True, "car_lane": car_lane})
        sess["step"] += 1
        mult = cfg["mults"][min(sess["step"] - 1, len(cfg["mults"]) - 1)]
        win_amt = round(sess["bet"] * mult, 2)
        finished = sess["step"] >= len(cfg["mults"])
        if finished:
            cow_sessions.pop(uid, None)
            async with pool.acquire() as c:
                await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
            await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (Коровка)")
        return web.json_response({"ok": True, "crash": False, "car_lane": car_lane, "step": sess["step"], "mult": mult, "win": win_amt, "finished": finished})
    if act == "cashout":
        if sess["step"] == 0:
            return web.json_response({"ok": False, "err": "Сделайте хотя бы 1 шаг"})
        mult = cfg["mults"][min(sess["step"] - 1, len(cfg["mults"]) - 1)]
        win_amt = round(sess["bet"] * mult, 2)
        cow_sessions.pop(uid, None)
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
        await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (Коровка)")
        return web.json_response({"ok": True, "win": win_amt})
    return web.json_response({"ok": False})

async def api_crash(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = data.get("action", "start")
    if act == "start":
        bet = float(data.get("bet", 1))
        if bet < 1:
            return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
        async with pool.acquire() as c:
            usr = await c.fetchrow("SELECT balance FROM users WHERE user_id=$1", uid)
            if usr["balance"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
        r = random.random()
        crash_at = 1.0 if r < 0.08 else round(min(25.0, 0.92 / (1.0 - r)), 2)
        crash_sessions[uid] = {"bet": bet, "crash_at": max(1.05, crash_at), "ts": time.time()}
        return web.json_response({"ok": True, "crash_at": crash_sessions[uid]["crash_at"]})
    if act == "cashout":
        sess = crash_sessions.pop(uid, None)
        if not sess:
            return web.json_response({"ok": False, "err": "Ракета уже улетела"})
        mult = float(data.get("mult", 1.0))
        if mult > sess["crash_at"] or mult < 1.01:
            return web.json_response({"ok": False, "err": "Взрыв произошёл раньше"})
        win_amt = round(sess["bet"] * mult, 2)
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
        await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (Ракета x{mult})")
        return web.json_response({"ok": True, "win": win_amt})
    return web.json_response({"ok": False})

async def api_pvp_join(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    bet = float(data.get("bet", 2))
    if bet < 1:
        return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT balance FROM users WHERE user_id=$1", uid)
        if usr["balance"] < bet:
            return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
        await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
    colors = ["#ef4444", "#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]
    found = False
    for p in pvp_state["players"]:
        if p["id"] == uid:
            p["bet"] = round(p["bet"] + bet, 2)
            found = True
            break
    if not found:
        col = colors[len(pvp_state["players"]) % len(colors)]
        pvp_state["players"].append({"id": uid, "name": u.get("first_name", "Игрок"), "bet": bet, "color": col})
    if len(pvp_state["players"]) >= 2 and pvp_state["status"] == "wait":
        pvp_state["status"] = "active"
        pvp_state["end_ts"] = int(time.time()) + 20
        asyncio.create_task(run_pvp_timer())
    return web.json_response({"ok": True, "pvp": pvp_state})

async def run_pvp_timer():
    await asyncio.sleep(20)
    if len(pvp_state["players"]) < 2:
        pvp_state["status"] = "wait"
        return
    total = sum(p["bet"] for p in pvp_state["players"])
    pick = random.uniform(0, total)
    acc = 0
    winner = pvp_state["players"][0]
    stop_deg = 180
    for p in pvp_state["players"]:
        start_deg = (acc / total) * 360
        acc += p["bet"]
        end_deg = (acc / total) * 360
        if pick <= acc:
            winner = p
            stop_deg = round((start_deg + end_deg) / 2, 1)
            break
    prize = round(total * 0.9, 2)
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", prize, winner["id"])
    await add_drop(winner["name"], f"{prize} ⭐ (PvP Арена)")
    pvp_state["last_win"] = {"name": winner["name"], "prize": prize, "deg": stop_deg}
    pvp_state["players"] = []
    pvp_state["status"] = "wait"
    pvp_state["end_ts"] = 0

async def api_promo(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    code = str(data.get("code", "")).strip().upper()
    async with pool.acquire() as c:
        pr = await c.fetchrow("SELECT * FROM promos WHERE code=$1 AND uses_left>0", code)
        if not pr:
            return web.json_response({"ok": False, "err": "Промокод не найден или закончился"})
        used = await c.fetchval("SELECT 1 FROM user_promos WHERE user_id=$1 AND code=$2", uid, code)
        if used:
            return web.json_response({"ok": False, "err": "Вы уже активировали этот код"})
        await c.execute("INSERT INTO user_promos (user_id, code) VALUES ($1, $2)", uid, code)
        await c.execute("UPDATE promos SET uses_left=uses_left-1 WHERE code=$1", code)
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", pr["reward"], uid)
    return web.json_response({"ok": True, "reward": pr["reward"]})

async def api_advent(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    now = int(time.time())
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT advent_day, last_advent FROM users WHERE user_id=$1", uid)
        if now - usr["last_advent"] < 86400:
            return web.json_response({"ok": False, "err": "Сегодняшняя награда уже получена"})
        next_day = (usr["advent_day"] % 14) + 1
        rew = ADVENT_REWARDS[next_day - 1]
        await c.execute("UPDATE users SET advent_day=$1, last_advent=$2 WHERE user_id=$3", next_day, now, uid)
        if rew["t"] == "stars":
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", rew["v"], uid)
        elif rew["t"] == "rub":
            await c.execute("UPDATE users SET rub=rub+$1 WHERE user_id=$2", rew["v"], uid)
        elif rew["t"] == "item":
            await c.execute("INSERT INTO inventory (user_id, item_key) VALUES ($1, $2)", uid, rew["k"])
    return web.json_response({"ok": True, "reward": rew, "day": next_day})

async def api_exchange(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    direction = data.get("dir", "to_rub")
    amt = float(data.get("amount", 0))
    if amt < 1:
        return web.json_response({"ok": False, "err": "Минимум 1"})
    async with pool.acquire() as c:
        usr = await c.fetchrow("SELECT balance, rub FROM users WHERE user_id=$1", uid)
        if direction == "to_rub":
            if usr["balance"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            got = round(amt * RUB_RATE, 2)
            await c.execute("UPDATE users SET balance=balance-$1, rub=rub+$2 WHERE user_id=$3", amt, got, uid)
        else:
            if usr["rub"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно рублей"})
            got = round(amt / RUB_RATE, 2)
            await c.execute("UPDATE users SET rub=rub-$1, balance=balance+$2 WHERE user_id=$3", amt, got, uid)
    return web.json_response({"ok": True})

async def api_task_check(req: web.Request):
    data = await req.json()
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
            return web.json_response({"ok": False, "err": f"Вы не подписаны на {t['channel']}"})
        await c.execute("INSERT INTO user_tasks (user_id, task_id) VALUES ($1, $2)", uid, tid)
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", t["reward"], uid)
    return web.json_response({"ok": True, "reward": t["reward"]})

async def api_inv_action(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    inv_id = int(data.get("inv_id", 0))
    act = data.get("action", "sell")
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT item_key FROM inventory WHERE id=$1 AND user_id=$2 AND status='active'", inv_id, uid)
        if not row or row["item_key"] not in ITEMS:
            return web.json_response({"ok": False, "err": "Предмет не найден"})
        it = ITEMS[row["item_key"]]
        if act == "sell":
            await c.execute("UPDATE inventory SET status='sold' WHERE id=$1", inv_id)
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", it["price"], uid)
            return web.json_response({"ok": True, "sold": it["price"]})
        if act == "withdraw":
            if it["nft"]:
                link = await bot.create_invoice_link(
                    title=f"Комиссия вывода {it['name']}",
                    description="Оплата комиссии сети за отправку коллекционного NFT подарка",
                    payload=f"nftfee_{inv_id}",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=25)]
                )
                return web.json_response({"ok": True, "invoice_url": link})
            await c.execute("UPDATE inventory SET status='withdrawn' WHERE id=$1", inv_id)
            try:
                await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД ПОДАРКА</b>" + chr(10) + f"Игрок: {u.get('first_name')} (<code>{uid}</code>, @{u.get('username')})" + chr(10) + f"Подарок: {it['emoji']} {it['name']}")
            except Exception:
                pass
            return web.json_response({"ok": True, "withdrawn": True})
    return web.json_response({"ok": False})

async def api_invoice(req: web.Request):
    data = await req.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    stars = max(1, min(10000, int(data.get("stars", 10))))
    bonus = min(10, stars // 10) if stars >= 10 else 0
    link = await bot.create_invoice_link(
        title=f"Пополнение {stars} ⭐",
        description=f"Зачисление {stars + bonus} ⭐ на баланс StarUp",
        payload=f"topup_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} Telegram Stars", amount=stars)]
    )
    return web.json_response({"ok": True, "url": link})

async def ton_watcher():
    url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=15"
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=15) as resp:
                    if resp.status == 200:
                        js = await resp.json()
                        for tx in js.get("result", []):
                            txh = tx.get("transaction_id", {}).get("hash", "")
                            in_msg = tx.get("in_msg", {})
                            val = int(in_msg.get("value", 0)) / 1e9
                            msg = str(in_msg.get("message", "")).strip()
                            if val > 0 and msg.startswith("star") and msg[4:].isdigit() and txh:
                                uid = int(msg[4:])
                                stars = round(val * TON_RATE, 2)
                                async with pool.acquire() as c:
                                    ex = await c.fetchval("SELECT 1 FROM ton_txs WHERE tx_hash=$1", txh)
                                    if not ex:
                                        await c.execute("INSERT INTO ton_txs (tx_hash) VALUES ($1)", txh)
                                        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", stars, uid)
                                        try:
                                            await bot.send_message(uid, f"💎 Получен перевод <b>{val:.3f} TON</b>! Начислено <b>{stars} ⭐</b>")
                                        except Exception:
                                            pass
        except Exception:
            pass
        await asyncio.sleep(25)

async def serve_app(req: web.Request):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(req: web.Request):
    upd = await req.json()
    await dp.feed_webhook_update(bot, upd)
    return web.Response(text="ok")

async def on_startup(app: web.Application):
    await init_db()
    if RENDER_EXTERNAL_URL:
        await bot.set_webhook(f"{RENDER_EXTERNAL_URL}/webhook", secret_token=WEBHOOK_SECRET)
    asyncio.create_task(ton_watcher())

def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_get("/", serve_app)
    app.router.add_get("/app", serve_app)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/case", api_case)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/crash", api_crash)
    app.router.add_post("/api/pvp_join", api_pvp_join)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/advent", api_advent)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/task_check", api_task_check)
    app.router.add_post("/api/inv_action", api_inv_action)
    app.router.add_post("/api/invoice", api_invoice)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", 8080)))

if __name__ == "__main__":
    main()
