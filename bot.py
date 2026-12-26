import os, asyncio, random, json, hmac, hashlib, time
from urllib.parse import parse_qsl
from datetime import datetime, timezone, timedelta
import asyncpg, aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret_77").strip()
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEMYzRm8kG5K9v5AAGzV2V8Q_xK_6r5AAJCAQACVp29CgABf_0AAQAB").strip()
REQ_CHANNEL = "@COHOCTbKANAL"
OWNER_USER = "@cohoctb"
NFT_WITHDRAW_FEE = 25

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
pool = None

GIFTS = {
    "bear": {"name": "Мишка", "emoji": "🧸", "stars": 15, "nft": False},
    "heart": {"name": "Сердце", "emoji": "💝", "stars": 15, "nft": False},
    "rose": {"name": "Роза", "emoji": "🌹", "stars": 25, "nft": False},
    "gift": {"name": "Подарок", "emoji": "🎁", "stars": 25, "nft": False},
    "cake": {"name": "Торт", "emoji": "🎂", "stars": 50, "nft": False},
    "rocket": {"name": "Ракета", "emoji": "🚀", "stars": 50, "nft": False},
    "trophy": {"name": "Кубок", "emoji": "🏆", "stars": 100, "nft": False},
    "ring": {"name": "Кольцо", "emoji": "💍", "stars": 100, "nft": False},
    "diamond": {"name": "Бриллиант", "emoji": "💎", "stars": 100, "nft": False},
    "lolpop": {"name": "Lol Pop NFT", "emoji": "🍭", "stars": 150, "nft": True},
    "calendar": {"name": "Desk Calendar NFT", "emoji": "📅", "stars": 180, "nft": True},
    "candle": {"name": "B-Day Candle NFT", "emoji": "🍬", "stars": 200, "nft": True},
    "tophat": {"name": "Top Hat NFT", "emoji": "🎩", "stars": 350, "nft": True},
    "watch": {"name": "Swiss Watch NFT", "emoji": "⌚", "stars": 550, "nft": True},
    "signet": {"name": "Signet Ring NFT", "emoji": "💍", "stars": 750, "nft": True},
    "cigar": {"name": "Vintage Cigar NFT", "emoji": "🍾", "stars": 1100, "nft": True},
    "cap": {"name": "Durov's Cap NFT", "emoji": "🧢", "stars": 2500, "nft": True},
    "pepe": {"name": "Plush Pepe NFT", "emoji": "🐸", "stars": 8500, "nft": True},
}

CASES = {
    "free": {"name": "Бесплатный (24ч)", "cost": 0, "curr": "stars", "items": [
        {"type": "stars", "val": 1, "label": "1 ⭐", "emoji": "⭐", "w": 55},
        {"type": "stars", "val": 2, "label": "2 ⭐", "emoji": "⭐", "w": 28},
        {"type": "stars", "val": 3, "label": "3 ⭐", "emoji": "🌟", "w": 12},
        {"type": "stars", "val": 5, "label": "5 ⭐", "emoji": "💫", "w": 4},
        {"type": "gift", "val": "bear", "label": "Мишка", "emoji": "🧸", "w": 1},
    ]},
    "farm": {"name": "Фарм Кейс", "cost": 1, "curr": "stars", "items": [
        {"type": "stars", "val": 0, "label": "Пусто", "emoji": "💨", "w": 34},
        {"type": "stars", "val": 1, "label": "1 ⭐", "emoji": "⭐", "w": 40},
        {"type": "stars", "val": 2, "label": "2 ⭐", "emoji": "🌟", "w": 18},
        {"type": "stars", "val": 3, "label": "3 ⭐", "emoji": "💫", "w": 6},
        {"type": "stars", "val": 5, "label": "5 ⭐", "emoji": "🔥", "w": 2},
    ]},
    "rub": {"name": "Рублёвый Кейс", "cost": 15, "curr": "rub", "items": [
        {"type": "rub", "val": 5, "label": "5 ₽", "emoji": "💵", "w": 45},
        {"type": "rub", "val": 15, "label": "15 ₽", "emoji": "💰", "w": 32},
        {"type": "rub", "val": 30, "label": "30 ₽", "emoji": "💎", "w": 16},
        {"type": "rub", "val": 75, "label": "75 ₽", "emoji": "🤑", "w": 5},
        {"type": "gift", "val": "bear", "label": "Мишка", "emoji": "🧸", "w": 2},
    ]},
    "ton": {"name": "TON Case", "cost": 10, "curr": "stars", "items": [
        {"type": "stars", "val": 4, "label": "4 ⭐", "emoji": "💠", "w": 44},
        {"type": "stars", "val": 10, "label": "10 ⭐", "emoji": "⭐", "w": 30},
        {"type": "gift", "val": "bear", "label": "Мишка", "emoji": "🧸", "w": 16},
        {"type": "gift", "val": "rose", "label": "Роза", "emoji": "🌹", "w": 7.5},
        {"type": "gift", "val": "rocket", "label": "Ракета", "emoji": "🚀", "w": 2},
        {"type": "gift", "val": "diamond", "label": "Бриллиант", "emoji": "💎", "w": 0.5},
    ]},
    "giftbox": {"name": "Gift Box", "cost": 15, "curr": "stars", "items": [
        {"type": "stars", "val": 6, "label": "6 ⭐", "emoji": "⭐", "w": 44},
        {"type": "gift", "val": "bear", "label": "Мишка", "emoji": "🧸", "w": 28},
        {"type": "gift", "val": "rose", "label": "Роза", "emoji": "🌹", "w": 18},
        {"type": "gift", "val": "cake", "label": "Торт", "emoji": "🎂", "w": 8},
        {"type": "gift", "val": "trophy", "label": "Кубок", "emoji": "🏆", "w": 2},
    ]},
    "nft": {"name": "Luxury NFT", "cost": 50, "curr": "stars", "items": [
        {"type": "stars", "val": 10, "label": "10 ⭐", "emoji": "⭐", "w": 45},
        {"type": "stars", "val": 15, "label": "15 ⭐", "emoji": "🌟", "w": 30},
        {"type": "stars", "val": 20, "label": "20 ⭐", "emoji": "💫", "w": 15},
        {"type": "gift", "val": "lolpop", "label": "Lol Pop NFT", "emoji": "🍭", "w": 6},
        {"type": "gift", "val": "calendar", "label": "Desk Calendar NFT", "emoji": "📅", "w": 3},
        {"type": "gift", "val": "watch", "label": "Swiss Watch NFT", "emoji": "⌚", "w": 1},
    ]},
    "durov": {"name": "Durov's Case", "cost": 150, "curr": "stars", "items": [
        {"type": "stars", "val": 45, "label": "45 ⭐", "emoji": "⭐", "w": 55},
        {"type": "gift", "val": "trophy", "label": "Кубок", "emoji": "🏆", "w": 25},
        {"type": "gift", "val": "tophat", "label": "Top Hat NFT", "emoji": "🎩", "w": 13},
        {"type": "gift", "val": "signet", "label": "Signet Ring NFT", "emoji": "💍", "w": 5.5},
        {"type": "gift", "val": "cap", "label": "Durov's Cap NFT", "emoji": "🧢", "w": 1.5},
    ]},
    "pepe": {"name": "Pepe Royal", "cost": 500, "curr": "stars", "items": [
        {"type": "stars", "val": 150, "label": "150 ⭐", "emoji": "⭐", "w": 60},
        {"type": "gift", "val": "watch", "label": "Swiss Watch NFT", "emoji": "⌚", "w": 24},
        {"type": "gift", "val": "cigar", "label": "Vintage Cigar NFT", "emoji": "🍾", "w": 11},
        {"type": "gift", "val": "cap", "label": "Durov's Cap NFT", "emoji": "🧢", "w": 4},
        {"type": "gift", "val": "pepe", "label": "Plush Pepe NFT", "emoji": "🐸", "w": 1},
    ]},
}

ADVENT_REWARDS = [
    {"day": 1, "type": "stars", "val": 1, "label": "1 ⭐"},
    {"day": 2, "type": "rub", "val": 3, "label": "3 ₽"},
    {"day": 3, "type": "stars", "val": 2, "label": "2 ⭐"},
    {"day": 4, "type": "rub", "val": 5, "label": "5 ₽"},
    {"day": 5, "type": "stars", "val": 3, "label": "3 ⭐"},
    {"day": 6, "type": "rub", "val": 8, "label": "8 ₽"},
    {"day": 7, "type": "stars", "val": 5, "label": "5 ⭐"},
    {"day": 8, "type": "rub", "val": 10, "label": "10 ₽"},
    {"day": 9, "type": "stars", "val": 4, "label": "4 ⭐"},
    {"day": 10, "type": "rub", "val": 15, "label": "15 ₽"},
    {"day": 11, "type": "stars", "val": 6, "label": "6 ⭐"},
    {"day": 12, "type": "rub", "val": 20, "label": "20 ₽"},
    {"day": 13, "type": "stars", "val": 8, "label": "8 ⭐"},
    {"day": 14, "type": "gift", "val": "bear", "label": "🧸 Мишка"},
]

COW_CONFIG = {
    "easy": {"lanes": 4, "mults": [1.22, 1.48, 1.80, 2.20, 2.70, 3.30, 4.10]},
    "med":  {"lanes": 3, "mults": [1.38, 1.90, 2.65, 3.70, 5.20, 7.30, 10.5]},
    "hard": {"lanes": 2, "mults": [1.85, 3.45, 6.40, 12.0, 22.5, 42.0, 80.0]},
}

cow_sessions = {}
rocket_sessions = {}
pvp_pot = {"bets": [], "ends_at": 0, "last_winner": None, "spin_deg": 0}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance INT DEFAULT 0,
                rub_balance INT DEFAULT 0,
                ref_by BIGINT,
                refs_count INT DEFAULT 0,
                last_free TIMESTAMP,
                advent_day INT DEFAULT 0,
                advent_last DATE
            );
            CREATE TABLE IF NOT EXISTS inventory (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                gift_key TEXT,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT,
                channel TEXT,
                reward INT DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS user_tasks (
                user_id BIGINT,
                task_id INT,
                PRIMARY KEY (user_id, task_id)
            );
            CREATE TABLE IF NOT EXISTS promos (
                code TEXT PRIMARY KEY,
                reward INT,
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
                item_emoji TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS ton_tx (
                tx_hash TEXT PRIMARY KEY
            );
        """)
        cnt = await c.fetchval("SELECT COUNT(*) FROM tasks WHERE channel=$1", REQ_CHANNEL)
        if cnt == 0:
            await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1, $2, 1)", "Подписка на основной канал", REQ_CHANNEL)

async def add_drop(name, label, emoji):
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops (user_name, item_label, item_emoji) VALUES ($1, $2, $3)", name[:14], label, emoji)
        await c.execute("DELETE FROM drops WHERE id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10)")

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

async def ensure_user(u: dict, ref_by=None):
    uid = int(u["id"])
    uname = u.get("username") or ""
    fname = u.get("first_name") or "Игрок"
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if not row:
            await c.execute("INSERT INTO users (user_id, username, first_name, ref_by) VALUES ($1,$2,$3,$4)", uid, uname, fname, ref_by)
            if ref_by and ref_by != uid:
                await c.execute("UPDATE users SET balance=balance+1, refs_count=refs_count+1 WHERE user_id=$1", ref_by)
        else:
            await c.execute("UPDATE users SET username=$1, first_name=$2 WHERE user_id=$3", uname, fname, uid)

@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    args = m.text.split()
    ref = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    await ensure_user(m.from_user.model_dump(), ref)
    if START_STICKER:
        try:
            await m.answer_sticker(START_STICKER)
        except Exception:
            pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=f"{RENDER_EXTERNAL_URL}/app"))],
        [InlineKeyboardButton(text="📢 Наш канал", url="https://t.me/COHOCTbKANAL")]
    ])
    await m.answer(f"👋 Привет, <b>{m.from_user.first_name}</b>!

Открывай кейсы, играй в Коровку, Ракету и Апгрейд, забирай подарки и реальные Telegram NFT!", parse_mode="HTML", reply_markup=kb)

@dp.message(Command("id"))
async def cmd_id(m: types.Message):
    await m.answer(f"Твой ID: <code>{m.from_user.id}</code>
ADMIN_ID в боте: <code>{ADMIN_ID}</code>", parse_mode="HTML")

@dp.message(Command("promo"))
async def cmd_promo(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ КОЛИЧЕСТВО</code>
Пример: <code>/promo RUBUP 2 50</code>", parse_mode="HTML")
    code = parts[1].upper()
    rew = int(parts[2])
    uses = int(parts[3])
    async with pool.acquire() as c:
        await c.execute("INSERT INTO promos (code, reward, uses_left) VALUES ($1,$2,$3) ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3", code, rew, uses)
    await m.answer(f"🎟 Промокод <b>{code}</b> (+{rew} ⭐, {uses} акт.) создан!", parse_mode="HTML")

@dp.message(Command("give"))
async def cmd_give(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) != 3:
        return await m.answer("Формат: <code>/give USER_ID СУММА</code>", parse_mode="HTML")
    uid, amt = int(parts[1]), int(parts[2])
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET balance=GREATEST(0, balance+$1) WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Баланс <code>{uid}</code> изменён на {amt} ⭐", parse_mode="HTML")

@dp.message(Command("addtask"))
async def cmd_addtask(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3:
        return await m.answer("Формат: <code>/addtask @channel Название</code>", parse_mode="HTML")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1,$2,1)", parts[2], parts[1])
    await m.answer(f"✅ Задание для {parts[1]} добавлено (+1 ⭐)!")

@dp.message(F.sticker)
async def on_sticker(m: types.Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID:
<code>{m.sticker.file_id}</code>", parse_mode="HTML")

@dp.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_paid(m: types.Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup_"):
        stars = int(payload.split("_")[1])
        bonus = min(10, stars // 10) if stars >= 10 else 0
        total = stars + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", total, uid)
        msg = f"💫 Баланс пополнен на <b>{stars} ⭐</b>" + (f" + <b>{bonus} ⭐</b> бонус!" if bonus else "!")
        await m.answer(msg, parse_mode="HTML")
    elif payload.startswith("nftfee_"):
        inv_id = int(payload.split("_")[1])
        async with pool.acquire() as c:
            item = await c.fetchrow("SELECT * FROM inventory WHERE id=$1 AND user_id=$2 AND status='active'", inv_id, uid)
            if item:
                await c.execute("UPDATE inventory SET status='withdrawn' WHERE id=$1", inv_id)
                g = GIFTS.get(item["gift_key"], {"name": item["gift_key"], "emoji": "💎"})
                await m.answer(f"✅ Комиссия 25 ⭐ оплачена! Заявка на вывод <b>{g['emoji']} {g['name']}</b> создана.
Напиши {OWNER_USER} за получением!", parse_mode="HTML")
                await bot.send_message(ADMIN_ID, f"💎 <b>ЗАЯВКА НА ВЫВОД NFT (оплачено 25 ⭐)</b>
Игрок: @{m.from_user.username} (<code>{uid}</code>)
Предмет: {g['emoji']} {g['name']}", parse_mode="HTML")

async def api_state(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    await ensure_user(u)
    uid = int(u["id"])
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        inv_rows = await c.fetch("SELECT id, gift_key FROM inventory WHERE user_id=$1 AND status='active' ORDER BY id DESC", uid)
        tasks = await c.fetch("SELECT t.id, t.title, t.channel, t.reward, (ut.user_id IS NOT NULL) as done FROM tasks t LEFT JOIN user_tasks ut ON t.id=ut.task_id AND ut.user_id=$1", uid)
        drops = await c.fetch("SELECT user_name, item_label, item_emoji FROM drops WHERE created_at > NOW() - INTERVAL '24 hours' ORDER BY id DESC LIMIT 10")
        top = await c.fetch("SELECT first_name, balance FROM users ORDER BY balance DESC LIMIT 10")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    free_cd = 0
    if user["last_free"]:
        diff = (now - user["last_free"]).total_seconds()
        if diff < 86400:
            free_cd = int(86400 - diff)

    today = datetime.now(timezone.utc).date()
    advent_can = (user["advent_last"] != today) and (user["advent_day"] < 14)

    inv = []
    for r in inv_rows:
        g = GIFTS.get(r["gift_key"], {"name": r["gift_key"], "emoji": "🎁", "stars": 10, "nft": False})
        inv.append({"id": r["id"], "key": r["gift_key"], **g})

    return web.json_response({
        "ok": True,
        "user": {"id": uid, "name": user["first_name"], "balance": user["balance"], "rub": user["rub_balance"], "refs": user["refs_count"]},
        "free_cd": free_cd,
        "cases": CASES,
        "gifts": GIFTS,
        "inventory": inv,
        "tasks": [dict(t) for t in tasks],
        "drops": [dict(d) for d in drops],
        "top": [dict(x) for x in top],
        "advent": {"day": user["advent_day"], "can_claim": advent_can, "rewards": ADVENT_REWARDS},
        "pvp": pvp_pot,
        "ton_wallet": TON_WALLET,
        "owner": OWNER_USER,
        "bot_username": (await bot.get_me()).username
    })

async def api_open_case(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    cid = data.get("case_id", "farm")
    case = CASES.get(cid)
    if not case:
        return web.json_response({"ok": False, "error": "Кейс не найден"})

    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if cid == "free":
            if not await check_sub(uid, REQ_CHANNEL):
                return web.json_response({"ok": False, "error": f"Сначала подпишись на {REQ_CHANNEL}"})
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if user["last_free"] and (now - user["last_free"]).total_seconds() < 86400:
                return web.json_response({"ok": False, "error": "Бесплатный кейс ещё перезаряжается"})
            await c.execute("UPDATE users SET last_free=$1 WHERE user_id=$2", now, uid)
        else:
            if case["curr"] == "rub":
                if user["rub_balance"] < case["cost"]:
                    return web.json_response({"ok": False, "error": "Недостаточно рублей"})
                await c.execute("UPDATE users SET rub_balance=rub_balance-$1 WHERE user_id=$2", case["cost"], uid)
            else:
                if user["balance"] < case["cost"]:
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", case["cost"], uid)

        items = case["items"]
        win = random.choices(items, weights=[i["w"] for i in items], k=1)[0]
        if win["type"] == "stars" and win["val"] > 0:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win["val"], uid)
        elif win["type"] == "rub" and win["val"] > 0:
            await c.execute("UPDATE users SET rub_balance=rub_balance+$1 WHERE user_id=$2", win["val"], uid)
        elif win["type"] == "gift":
            await c.execute("INSERT INTO inventory (user_id, gift_key) VALUES ($1,$2)", uid, win["val"])

        if (win["type"] == "gift") or (win["type"] == "stars" and win["val"] >= 5) or (win["type"] == "rub" and win["val"] >= 30):
            await add_drop(user["first_name"], win["label"], win["emoji"])

        u_new = await c.fetchrow("SELECT balance, rub_balance FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "win": win, "balance": u_new["balance"], "rub": u_new["rub_balance"]})

async def api_cow(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    action = data.get("action")

    if action == "start":
        bet = int(data.get("bet", 2))
        diff = data.get("diff", "easy")
        cfg = COW_CONFIG.get(diff, COW_CONFIG["easy"])
        if bet < 1:
            return web.json_response({"ok": False, "error": "Мин. ставка 1 ⭐"})
        async with pool.acquire() as c:
            bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
            if bal < bet:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
            new_bal = bal - bet
        cars = [random.randint(0, cfg["lanes"] - 1) for _ in range(7)]
        cow_sessions[uid] = {"bet": bet, "diff": diff, "step": 0, "cars": cars}
        return web.json_response({"ok": True, "step": 0, "mult": 1.0, "balance": new_bal})

    sess = cow_sessions.get(uid)
    if not sess:
        return web.json_response({"ok": False, "error": "Игра не начата"})
    cfg = COW_CONFIG[sess["diff"]]

    if action == "step":
        lane = int(data.get("lane", 0))
        step = sess["step"]
        car_lane = sess["cars"][step]
        if lane == car_lane:
            del cow_sessions[uid]
            return web.json_response({"ok": True, "hit": True, "car_lane": car_lane})
        sess["step"] += 1
        mult = cfg["mults"][sess["step"] - 1]
        win_amt = max(1, int(round(sess["bet"] * mult)))
        if sess["step"] >= 7:
            del cow_sessions[uid]
            async with pool.acquire() as c:
                await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
                new_bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
            await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (Коровка)", "🐮")
            return web.json_response({"ok": True, "hit": False, "finished": True, "car_lane": car_lane, "win": win_amt, "balance": new_bal})
        return web.json_response({"ok": True, "hit": False, "finished": False, "car_lane": car_lane, "step": sess["step"], "mult": mult, "win": win_amt})

    if action == "cashout":
        if sess["step"] == 0:
            return web.json_response({"ok": False, "error": "Сделай хотя бы 1 шаг"})
        mult = cfg["mults"][sess["step"] - 1]
        win_amt = max(1, int(round(sess["bet"] * mult)))
        del cow_sessions[uid]
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
            new_bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
        if win_amt >= 5:
            await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (Коровка)", "🐮")
        return web.json_response({"ok": True, "win": win_amt, "balance": new_bal})

    return web.json_response({"ok": False})

async def api_rocket(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    action = data.get("action")

    if action == "start":
        bet = int(data.get("bet", 2))
        if bet < 1:
            return web.json_response({"ok": False, "error": "Мин. ставка 1 ⭐"})
        async with pool.acquire() as c:
            bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
            if bal < bet:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
            new_bal = bal - bet
        r = random.random()
        if r < 0.08:
            crash = 1.00
        else:
            crash = round(min(25.0, 0.92 / (1.0 - r)), 2)
        rocket_sessions[uid] = {"bet": bet, "crash": crash, "started": time.time()}
        return web.json_response({"ok": True, "crash": crash, "balance": new_bal})

    if action == "cashout":
        sess = rocket_sessions.get(uid)
        if not sess:
            return web.json_response({"ok": False, "error": "Полёт не активен"})
        mult = float(data.get("mult", 1.0))
        del rocket_sessions[uid]
        if mult > sess["crash"] or mult < 1.01:
            return web.json_response({"ok": False, "error": "Ракета уже взорвалась!"})
        win_amt = max(1, int(round(sess["bet"] * mult)))
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", win_amt, uid)
            new_bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
        if win_amt >= 5:
            await add_drop(u.get("first_name", "Игрок"), f"{win_amt} ⭐ (x{mult})", "🚀")
        return web.json_response({"ok": True, "win": win_amt, "balance": new_bal})

    return web.json_response({"ok": False})

async def api_upgrade(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    inv_id = data.get("inv_id")
    bet_stars = int(data.get("bet_stars", 0))
    target_gift = data.get("target_gift")
    mult = float(data.get("mult", 2.0))

    async with pool.acquire() as c:
        if inv_id:
            item = await c.fetchrow("SELECT * FROM inventory WHERE id=$1 AND user_id=$2 AND status='active'", int(inv_id), uid)
            if not item:
                return web.json_response({"ok": False, "error": "Предмет не найден"})
            stake_val = GIFTS[item["gift_key"]]["stars"]
            await c.execute("UPDATE inventory SET status='upgraded' WHERE id=$1", int(inv_id))
        else:
            if bet_stars < 1:
                return web.json_response({"ok": False, "error": "Мин. ставка 1 ⭐"})
            bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
            if bal < bet_stars:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet_stars, uid)
            stake_val = bet_stars

        if target_gift and target_gift in GIFTS:
            target_val = GIFTS[target_gift]["stars"]
            if target_val <= stake_val:
                return web.json_response({"ok": False, "error": "Цель должна быть дороже ставки"})
            chance = round(min(80.0, max(1.0, (stake_val / target_val) * 88.0)), 1)
        else:
            target_gift = None
            target_val = int(round(stake_val * mult))
            chance = round(min(80.0, max(5.0, 88.0 / mult)), 1)

        roll = round(random.uniform(0, 100), 2)
        won = roll <= chance
        if won:
            if target_gift:
                await c.execute("INSERT INTO inventory (user_id, gift_key) VALUES ($1,$2)", uid, target_gift)
                g = GIFTS[target_gift]
                await add_drop(u.get("first_name", "Игрок"), g["name"], g["emoji"])
            else:
                await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", target_val, uid)
                if target_val >= 5:
                    await add_drop(u.get("first_name", "Игрок"), f"{target_val} ⭐ (Апгрейд)", "⚡")
        new_bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "won": won, "roll": roll, "chance": chance, "balance": new_bal})

async def api_pvp_bet(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    bet = int(data.get("bet", 2))
    if bet < 1:
        return web.json_response({"ok": False, "error": "Мин. ставка 1 ⭐"})
    async with pool.acquire() as c:
        bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
        if bal < bet:
            return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
        await c.execute("UPDATE users SET balance=balance-$1 WHERE user_id=$2", bet, uid)
        new_bal = bal - bet

    colors = ["#3b82f6", "#ec4899", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444"]
    existing = next((b for b in pvp_pot["bets"] if b["uid"] == uid), None)
    if existing:
        existing["bet"] += bet
    else:
        pvp_pot["bets"].append({"uid": uid, "name": u.get("first_name", "Игрок")[:12], "bet": bet, "color": colors[len(pvp_pot["bets"]) % len(colors)]})

    if len(pvp_pot["bets"]) >= 2 and pvp_pot["ends_at"] == 0:
        pvp_pot["ends_at"] = int(time.time()) + 20

    return web.json_response({"ok": True, "pvp": pvp_pot, "balance": new_bal})

async def pvp_loop():
    while True:
        await asyncio.sleep(1)
        if pvp_pot["ends_at"] > 0 and time.time() >= pvp_pot["ends_at"]:
            bets = pvp_pot["bets"]
            if len(bets) >= 2:
                total = sum(b["bet"] for b in bets)
                prize = max(1, int(total * 0.9))
                stop_deg = random.randint(0, 359)
                acc = 0.0
                winner = bets[-1]
                for b in bets:
                    span = (b["bet"] / total) * 360.0
                    if acc <= stop_deg < acc + span:
                        winner = b
                        break
                    acc += span
                async with pool.acquire() as c:
                    await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", prize, winner["uid"])
                await add_drop(winner["name"], f"{prize} ⭐ (PvP Арена)", "⚔️")
                pvp_pot["last_winner"] = {"name": winner["name"], "prize": prize, "deg": stop_deg}
            pvp_pot["bets"] = []
            pvp_pot["ends_at"] = 0

async def api_advent_claim(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    today = datetime.now(timezone.utc).date()
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if user["advent_last"] == today or user["advent_day"] >= 14:
            return web.json_response({"ok": False, "error": "Сегодняшняя награда уже получена"})
        next_day = user["advent_day"] + 1
        rew = ADVENT_REWARDS[next_day - 1]
        if rew["type"] == "stars":
            await c.execute("UPDATE users SET balance=balance+$1, advent_day=$2, advent_last=$3 WHERE user_id=$4", rew["val"], next_day, today, uid)
        elif rew["type"] == "rub":
            await c.execute("UPDATE users SET rub_balance=rub_balance+$1, advent_day=$2, advent_last=$3 WHERE user_id=$4", rew["val"], next_day, today, uid)
        else:
            await c.execute("INSERT INTO inventory (user_id, gift_key) VALUES ($1,$2)", uid, rew["val"])
            await c.execute("UPDATE users SET advent_day=$1, advent_last=$2 WHERE user_id=$3", next_day, today, uid)
    return web.json_response({"ok": True, "reward": rew, "day": next_day})

async def api_promo(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    code = data.get("code", "").strip().upper()
    async with pool.acquire() as c:
        p = await c.fetchrow("SELECT * FROM promos WHERE code=$1 AND uses_left > 0", code)
        if not p:
            return web.json_response({"ok": False, "error": "Промокод не найден или закончился"})
        used = await c.fetchval("SELECT 1 FROM promo_uses WHERE user_id=$1 AND code=$2", uid, code)
        if used:
            return web.json_response({"ok": False, "error": "Ты уже активировал этот промокод"})
        await c.execute("INSERT INTO promo_uses (user_id, code) VALUES ($1,$2)", uid, code)
        await c.execute("UPDATE promos SET uses_left=uses_left-1 WHERE code=$1", code)
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", p["reward"], uid)
        bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "reward": p["reward"], "balance": bal})

async def api_task_check(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    tid = int(data.get("task_id", 0))
    async with pool.acquire() as c:
        task = await c.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
        if not task:
            return web.json_response({"ok": False, "error": "Задание не найдено"})
        done = await c.fetchval("SELECT 1 FROM user_tasks WHERE user_id=$1 AND task_id=$2", uid, tid)
        if done:
            return web.json_response({"ok": False, "error": "Уже выполнено"})
        if not await check_sub(uid, task["channel"]):
            return web.json_response({"ok": False, "error": f"Подпишись на {task['channel']}"})
        await c.execute("INSERT INTO user_tasks (user_id, task_id) VALUES ($1,$2)", uid, tid)
        await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", task["reward"], uid)
        bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "balance": bal})

async def api_exchange(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    direction = data.get("dir", "to_rub")
    amt = int(data.get("amount", 0))
    if amt < 2:
        return web.json_response({"ok": False, "error": "Минимум 2"})
    async with pool.acquire() as c:
        user = await c.fetchrow("SELECT balance, rub_balance FROM users WHERE user_id=$1", uid)
        if direction == "to_rub":
            if user["balance"] < amt:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            rub_add = int(amt * 1.5)
            await c.execute("UPDATE users SET balance=balance-$1, rub_balance=rub_balance+$2 WHERE user_id=$3", amt, rub_add, uid)
        else:
            if user["rub_balance"] < amt:
                return web.json_response({"ok": False, "error": "Недостаточно рублей"})
            stars_add = max(1, int(amt // 1.5))
            await c.execute("UPDATE users SET rub_balance=rub_balance-$1, balance=balance+$2 WHERE user_id=$3", amt, stars_add, uid)
        u_new = await c.fetchrow("SELECT balance, rub_balance FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "balance": u_new["balance"], "rub": u_new["rub_balance"]})

async def api_inv_action(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = int(u["id"])
    inv_id = int(data.get("inv_id", 0))
    act = data.get("action")
    async with pool.acquire() as c:
        item = await c.fetchrow("SELECT * FROM inventory WHERE id=$1 AND user_id=$2 AND status='active'", inv_id, uid)
        if not item:
            return web.json_response({"ok": False, "error": "Предмет не найден"})
        g = GIFTS.get(item["gift_key"], {"name": item["gift_key"], "emoji": "🎁", "stars": 10, "nft": False})
        if act == "sell":
            await c.execute("UPDATE inventory SET status='sold' WHERE id=$1", inv_id)
            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", g["stars"], uid)
            bal = await c.fetchval("SELECT balance FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "balance": bal})
        if act == "withdraw":
            if g.get("nft"):
                link = await bot.create_invoice_link(
                    title=f"Комиссия вывода {g['name']}",
                    description="Оплата комиссии сети Telegram за отправку NFT подарка",
                    payload=f"nftfee_{inv_id}",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=NFT_WITHDRAW_FEE)]
                )
                return web.json_response({"ok": True, "need_invoice": True, "invoice_link": link})
            await c.execute("UPDATE inventory SET status='withdrawn' WHERE id=$1", inv_id)
            await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД ПОДАРКА</b>
Игрок: @{u.get('username')} (<code>{uid}</code>)
Подарок: {g['emoji']} {g['name']}", parse_mode="HTML")
            return web.json_response({"ok": True, "need_invoice": False})
    return web.json_response({"ok": False})

async def api_invoice(request):
    data = await request.json()
    u = verify_tg(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    stars = max(1, min(2500, int(data.get("stars", 10))))
    bonus = min(10, stars // 10) if stars >= 10 else 0
    link = await bot.create_invoice_link(
        title=f"Пополнение {stars} ⭐" + (f" (+{bonus} ⭐ бонус)" if bonus else ""),
        description="Пополнение баланса в StarUp",
        payload=f"topup_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars + bonus} Stars", amount=stars)]
    )
    return web.json_response({"ok": True, "link": link})

async def ton_watcher():
    while True:
        await asyncio.sleep(25)
        try:
            url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=10"
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=10) as resp:
                    js = await resp.json()
            for tx in js.get("result", []):
                h = tx.get("transaction_id", {}).get("hash")
                in_msg = tx.get("in_msg", {})
                val = int(in_msg.get("value", 0))
                msg = str(in_msg.get("message", "")).strip()
                if h and val > 0 and msg.startswith("star") and msg[4:].isdigit():
                    uid = int(msg[4:])
                    stars = max(1, int((val / 1e9) * 50))
                    async with pool.acquire() as c:
                        exists = await c.fetchval("SELECT 1 FROM ton_tx WHERE tx_hash=$1", h)
                        if not exists:
                            await c.execute("INSERT INTO ton_tx (tx_hash) VALUES ($1)", h)
                            await c.execute("UPDATE users SET balance=balance+$1 WHERE user_id=$2", stars, uid)
                            try:
                                await bot.send_message(uid, f"💎 Пополнение TON подтверждено! Начислено <b>{stars} ⭐</b>", parse_mode="HTML")
                            except Exception:
                                pass
        except Exception:
            pass

async def index_page(request):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(request):
    update_data = await request.json()
    await dp.feed_webhook_update(bot, update_data)
    return web.Response(text="ok")

async def on_startup(app):
    await init_db()
    if RENDER_EXTERNAL_URL:
        await bot.set_webhook(f"{RENDER_EXTERNAL_URL}/webhook", secret_token=WEBHOOK_SECRET, drop_pending_updates=True)
    asyncio.create_task(pvp_loop())
    asyncio.create_task(ton_watcher())

def main():
    app = web.Application()
    app.router.add_get("/app", index_page)
    app.router.add_get("/", index_page)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/rocket", api_rocket)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/pvp_bet", api_pvp_bet)
    app.router.add_post("/api/advent_claim", api_advent_claim)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/task_check", api_task_check)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/inv_action", api_inv_action)
    app.router.add_post("/api/invoice", api_invoice)
    app.on_startup.append(on_startup)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", 8080)))

if __name__ == "__main__":
    main()
