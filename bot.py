import os, json, time, hmac, hashlib, random, asyncio, logging
from urllib.parse import parse_qsl
from aiohttp import web
import aiohttp, asyncpg
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ["BOT_TOKEN"]
DATABASE_URL = os.environ["DATABASE_URL"]
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "starup_secret_key")
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7027068118"))
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_RATE_STARS = 50
START_STICKER = os.environ.get("START_STICKER", "CAACAgIAAxkBAAEL_1NmX9x_8QAB1234567890")
CHANNEL_USERNAME = "@COHOCTbKANAL"
SUPPORT_USER = "@cohoctb"
NFT_FEE_XTR = 25

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
pool: asyncpg.Pool = None

ITEMS_DB = {
    "bear": {"name": "Мишка", "emoji": "🧸", "price": 15, "nft": False},
    "heart": {"name": "Сердце", "emoji": "💝", "price": 15, "nft": False},
    "rose": {"name": "Роза", "emoji": "🌹", "price": 25, "nft": False},
    "gift": {"name": "Подарок", "emoji": "🎁", "price": 25, "nft": False},
    "cake": {"name": "Торт", "emoji": "🎂", "price": 50, "nft": False},
    "rocket": {"name": "Ракета", "emoji": "🚀", "price": 50, "nft": False},
    "cup": {"name": "Кубок", "emoji": "🏆", "price": 100, "nft": False},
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
    "pepe": {"name": "Plush Pepe NFT", "emoji": "🐸", "price": 8500, "nft": True},
}

CASES = {
    "free": {"name": "Бесплатный (24ч)", "cost": 0, "curr": "stars", "pool": [("stars", 1, 50), ("stars", 2, 28), ("stars", 3, 14), ("stars", 5, 6), ("item", "bear", 2)]},
    "farm": {"name": "Фарм Кейс", "cost": 1, "curr": "stars", "pool": [("stars", 0, 34), ("stars", 1, 40), ("stars", 2, 18), ("stars", 3, 6), ("stars", 5, 2)]},
    "rub": {"name": "Рублёвый Кейс", "cost": 15, "curr": "rub", "pool": [("rub", 5, 42), ("rub", 15, 32), ("rub", 25, 16), ("rub", 50, 7), ("item", "bear", 3)]},
    "ton": {"name": "TON Case", "cost": 10, "curr": "stars", "pool": [("stars", 4, 44), ("stars", 10, 30), ("item", "bear", 16), ("item", "rose", 7.5), ("item", "rocket", 2), ("item", "diamond", 0.5)]},
    "gift": {"name": "Gift Box", "cost": 15, "curr": "stars", "pool": [("stars", 6, 42), ("item", "bear", 28), ("item", "rose", 18), ("item", "cake", 9), ("item", "cup", 2.5), ("item", "lolpop", 0.5)]},
    "nft": {"name": "Luxury NFT", "cost": 50, "curr": "stars", "pool": [("stars", 15, 55), ("stars", 25, 35), ("item", "lolpop", 5), ("item", "candle", 3), ("item", "tophat", 1.5), ("item", "watch", 0.5)]},
    "durov": {"name": "Durov Case", "cost": 150, "curr": "stars", "pool": [("stars", 50, 52), ("stars", 80, 34), ("item", "tophat", 7), ("item", "watch", 4), ("item", "cigar", 2.2), ("item", "cap", 0.8)]},
    "pepe": {"name": "Pepe Royal", "cost": 500, "curr": "stars", "pool": [("stars", 150, 50), ("stars", 280, 35), ("item", "watch", 8), ("item", "cigar", 4.5), ("item", "cap", 2), ("item", "pepe", 0.5)]},
}

ADVENT_REWARDS = [
    {"day": 1, "type": "stars", "val": 1, "label": "1 ⭐"},
    {"day": 2, "type": "rub", "val": 3, "label": "3 ₽"},
    {"day": 3, "type": "stars", "val": 2, "label": "2 ⭐"},
    {"day": 4, "type": "rub", "val": 5, "label": "5 ₽"},
    {"day": 5, "type": "stars", "val": 3, "label": "3 ⭐"},
    {"day": 6, "type": "rub", "val": 8, "label": "8 ₽"},
    {"day": 7, "type": "item", "val": "bear", "label": "🧸 Мишка"},
    {"day": 8, "type": "stars", "val": 4, "label": "4 ⭐"},
    {"day": 9, "type": "rub", "val": 10, "label": "10 ₽"},
    {"day": 10, "type": "stars", "val": 5, "label": "5 ⭐"},
    {"day": 11, "type": "rub", "val": 15, "label": "15 ₽"},
    {"day": 12, "type": "stars", "val": 7, "label": "7 ⭐"},
    {"day": 13, "type": "item", "val": "rose", "label": "🌹 Роза"},
    {"day": 14, "type": "item", "val": "cake", "label": "🎂 Торт"},
]

COW_MULTS = {
    "easy": [1.22, 1.50, 1.85, 2.30, 2.85, 3.60, 4.50],
    "med": [1.38, 1.92, 2.70, 3.85, 5.50, 7.90, 11.5],
    "hard": [1.85, 3.45, 6.50, 12.2, 23.0, 44.0, 85.0],
}
COW_SAFE = {"easy": 3, "med": 2, "hard": 2}
COW_TOTAL = {"easy": 4, "med": 3, "hard": 4}

pvp_round = {"id": 1, "bets": [], "ends_at": 0, "last_result": None}
cow_sessions = {}
crash_sessions = {}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                stars DOUBLE PRECISION DEFAULT 0,
                rub DOUBLE PRECISION DEFAULT 0,
                ref_by BIGINT,
                refs_count INT DEFAULT 0,
                free_case_at BIGINT DEFAULT 0,
                advent_day INT DEFAULT 0,
                advent_last BIGINT DEFAULT 0,
                created_at BIGINT DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS inventory (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                item_key TEXT,
                status TEXT DEFAULT 'owned',
                created_at BIGINT DEFAULT 0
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
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT,
                channel TEXT,
                reward DOUBLE PRECISION DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS task_uses (
                user_id BIGINT,
                task_id INT,
                PRIMARY KEY (user_id, task_id)
            );
            CREATE TABLE IF NOT EXISTS drops (
                id SERIAL PRIMARY KEY,
                user_name TEXT,
                title TEXT,
                created_at BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_tx (
                tx_hash TEXT PRIMARY KEY,
                user_id BIGINT,
                stars DOUBLE PRECISION
            );
        """)
        cnt = await c.fetchval("SELECT COUNT(*) FROM tasks")
        if cnt == 0:
            await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1, $2, 1)", "Подписка на основной канал", CHANNEL_USERNAME)

async def add_drop(name: str, title: str):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops (user_name, title, created_at) VALUES ($1, $2, $3)", name[:14], title, now)
        await c.execute("DELETE FROM drops WHERE id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10) OR created_at < $1", now - 86400)

def verify_init_data(init_data: str):
    try:
        vals = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = vals.pop("hash", "")
        data_check = "\n".join(f"{k}={v}" for k, v in sorted(vals.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if calc != hash_val:
            return None
        return json.loads(vals.get("user", "{}"))
    except Exception:
        return None

async def ensure_user(uid: int, uname: str = "", fname: str = "Игрок", ref_by: int = None):
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if not row:
            await c.execute(
                "INSERT INTO users (user_id, username, first_name, stars, rub, ref_by, created_at) VALUES ($1,$2,$3,0,0,$4,$5)",
                uid, uname or "", fname or "Игрок", ref_by, int(time.time())
            )
            if ref_by and ref_by != uid:
                await c.execute("UPDATE users SET stars=stars+1, refs_count=refs_count+1 WHERE user_id=$1", ref_by)
            row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        return row

async def check_sub(uid: int, channel: str) -> bool:
    try:
        m = await bot.get_chat_member(channel, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False

@dp.message(CommandStart())
async def cmd_start(m: Message):
    args = m.text.split()
    ref = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    await ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name, ref)
    try:
        await m.answer_sticker(START_STICKER)
    except Exception:
        pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=f"{RENDER_URL}/app"))],
        [InlineKeyboardButton(text="📢 Наш канал", url="https://t.me/COHOCTbKANAL"), InlineKeyboardButton(text="🎁 Вывод", url="https://t.me/cohoctb")]
    ])
    await m.answer(f"Привет, <b>{m.from_user.first_name}</b>!\nДобро пожаловать в <b>StarUp</b> — открывай кейсы, играй в Коровку, Ракету, Апгрейд и забирай реальные подарки Telegram!", reply_markup=kb)

@dp.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"Твой Telegram ID: <code>{m.from_user.id}</code>\nADMIN_ID в системе: <code>{ADMIN_ID}</code>")

@dp.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"Нет прав. Твой ID: <code>{m.from_user.id}</code>")
    parts = m.text.split()
    if len(parts) != 4:
        return await m.answer("Формат: <code>/promo КОД НАГРАДА АКТИВАЦИИ</code>\nПример: <code>/promo RUBUP 2 50</code>")
    code = parts[1].upper()
    try:
        rew = float(parts[2])
        uses = int(parts[3])
    except ValueError:
        return await m.answer("Ошибка в числах. Пример: <code>/promo RUBUP 2 50</code>")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO promos (code, reward, uses_left) VALUES ($1,$2,$3) ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3", code, rew, uses)
    await m.answer(f"🎟 Промокод <b>{code}</b> на <b>+{rew} ⭐</b> ({uses} акт.) успешно создан!")

@dp.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) != 3:
        return await m.answer("Формат: <code>/give USER_ID ЗВЁЗДЫ</code>")
    uid, amt = int(parts[1]), float(parts[2])
    await ensure_user(uid)
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET stars=GREATEST(0, stars+$1) WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Баланс <code>{uid}</code> изменён на {amt} ⭐")

@dp.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3:
        return await m.answer("Формат: <code>/addtask @channel Название задания</code>")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks (title, channel, reward) VALUES ($1, $2, 1)", parts[2], parts[1])
    await m.answer(f"✅ Задание добавлено: {parts[2]} ({parts[1]})")

@dp.message(F.sticker)
async def on_sticker(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID:\n<code>{m.sticker.file_id}</code>")

@dp.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_success_pay(m: Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup:"):
        base = int(payload.split(":")[1])
        bonus = min(10, base // 10)
        total = base + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", total, uid)
        await m.answer(f"✅ Оплата прошла! Начислено <b>{total} ⭐</b> (включая бонус +{bonus} ⭐).")
    elif payload.startswith("nftfee:"):
        inv_id = int(payload.split(":")[1])
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE inventory SET status='withdrawn' WHERE id=$1 AND user_id=$2 AND status='owned' RETURNING item_key", inv_id, uid)
        if row:
            it = ITEMS_DB[row["item_key"]]
            await m.answer(f"✅ Комиссия {NFT_FEE_XTR} ⭐ оплачена! Заявка на вывод <b>{it['emoji']} {it['name']}</b> создана. Напишите {SUPPORT_USER} для получения.")
            try:
                await bot.send_message(ADMIN_ID, f"💎 <b>ЗАЯВКА НА ВЫВОД NFT</b>\nИгрок: @{m.from_user.username or uid} (<code>{uid}</code>)\nПредмет: {it['emoji']} {it['name']}\nКомиссия {NFT_FEE_XTR} XTR оплачена!")
            except Exception:
                pass

async def api_auth(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    row = await ensure_user(uid, u.get("username", ""), u.get("first_name", "Игрок"))
    async with pool.acquire() as c:
        inv = await c.fetch("SELECT id, item_key FROM inventory WHERE user_id=$1 AND status='owned' ORDER BY id DESC", uid)
        tasks = await c.fetch("SELECT t.id, t.title, t.channel, t.reward, (tu.user_id IS NOT NULL) AS done FROM tasks t LEFT JOIN task_uses tu ON t.id=tu.task_id AND tu.user_id=$1 ORDER BY t.id", uid)
        drops = await c.fetch("SELECT user_name, title FROM drops ORDER BY id DESC LIMIT 10")
    me = await bot.get_me()
    return web.json_response({
        "ok": True,
        "user": {
            "id": uid,
            "name": row["first_name"],
            "stars": round(row["stars"], 2),
            "rub": round(row["rub"], 2),
            "refs": row["refs_count"],
            "free_left": max(0, row["free_case_at"] - int(time.time())),
            "advent_day": row["advent_day"],
            "advent_ready": (int(time.time()) - row["advent_last"]) >= 82800 and row["advent_day"] < 14,
            "ref_link": f"https://t.me/{me.username}?start={uid}",
            "ton_wallet": TON_WALLET,
            "ton_memo": f"star{uid}",
            "ton_rate": TON_RATE_STARS,
        },
        "inventory": [{"id": r["id"], "key": r["item_key"], **ITEMS_DB[r["item_key"]]} for r in inv],
        "tasks": [dict(t) for t in tasks],
        "drops": [dict(d) for d in drops],
        "items_db": ITEMS_DB,
        "cases": CASES,
        "advent": ADVENT_REWARDS,
        "pvp": pvp_round,
    })

async def api_case(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    cid = body.get("case_id")
    cs = CASES.get(cid)
    if not cs:
        return web.json_response({"ok": False, "error": "Кейс не найден"})
    now = int(time.time())
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if cid == "free":
            if not await check_sub(uid, CHANNEL_USERNAME):
                return web.json_response({"ok": False, "error": f"Подпишитесь на {CHANNEL_USERNAME}!"})
            if row["free_case_at"] > now:
                return web.json_response({"ok": False, "error": "Бесплатный кейс ещё перезаряжается"})
            await c.execute("UPDATE users SET free_case_at=$1 WHERE user_id=$2", now + 86400, uid)
        else:
            col = "stars" if cs["curr"] == "stars" else "rub"
            if row[col] < cs["cost"]:
                return web.json_response({"ok": False, "error": "Недостаточно средств"})
            await c.execute(f"UPDATE users SET {col}={col}-$1 WHERE user_id=$2", cs["cost"], uid)

        weights = [x[2] for x in cs["pool"]]
        win = random.choices(cs["pool"], weights=weights, k=1)[0]
        w_type, w_val = win[0], win[1]
        res_obj = {}
        if w_type == "stars":
            if w_val > 0:
                await c.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", w_val, uid)
                await add_drop(row["first_name"], f"{w_val} ⭐")
            res_obj = {"type": "stars", "val": w_val, "label": f"{w_val} ⭐", "emoji": "⭐"}
        elif w_type == "rub":
            await c.execute("UPDATE users SET rub=rub+$1 WHERE user_id=$2", w_val, uid)
            await add_drop(row["first_name"], f"{w_val} ₽")
            res_obj = {"type": "rub", "val": w_val, "label": f"{w_val} ₽", "emoji": "₽"}
        else:
            it = ITEMS_DB[w_val]
            await c.execute("INSERT INTO inventory (user_id, item_key, created_at) VALUES ($1,$2,$3)", uid, w_val, now)
            await add_drop(row["first_name"], f"{it['emoji']} {it['name']}")
            res_obj = {"type": "item", "key": w_val, "label": it["name"], "emoji": it["emoji"], "price": it["price"]}

        upd = await c.fetchrow("SELECT stars, rub, free_case_at FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "win": res_obj, "stars": round(upd["stars"], 2), "rub": round(upd["rub"], 2), "free_left": max(0, upd["free_case_at"] - now)})

async def api_upgrade(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    bet_type = body.get("bet_type")
    target_key = body.get("target_key")
    target = ITEMS_DB.get(target_key)
    if not target:
        return web.json_response({"ok": False, "error": "Выберите цель"})
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
        if bet_type == "stars":
            bet_val = float(body.get("bet_val", 0))
            if bet_val < 1 or bet_val >= target["price"] or row["stars"] < bet_val:
                return web.json_response({"ok": False, "error": "Некорректная ставка"})
            await c.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet_val, uid)
        else:
            inv_id = int(body.get("inv_id", 0))
            inv = await c.fetchrow("DELETE FROM inventory WHERE id=$1 AND user_id=$2 AND status='owned' RETURNING item_key", inv_id, uid)
            if not inv:
                return web.json_response({"ok": False, "error": "Предмет не найден"})
            bet_val = ITEMS_DB[inv["item_key"]]["price"]
            if bet_val >= target["price"]:
                return web.json_response({"ok": False, "error": "Цель должна быть дороже ставки"})

        chance = round(min(75.0, max(1.0, (bet_val / target["price"]) * 88.0)), 2)
        roll = round(random.uniform(0.01, 100.0), 2)
        won = roll <= chance
        if won:
            await c.execute("INSERT INTO inventory (user_id, item_key, created_at) VALUES ($1,$2,$3)", uid, target_key, int(time.time()))
            await add_drop(row["first_name"], f"{target['emoji']} {target['name']}")
        upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "won": won, "chance": chance, "roll": roll, "stars": round(upd["stars"], 2)})

async def api_cow(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    act = body.get("action")
    if act == "start":
        bet = float(body.get("bet", 1))
        diff = body.get("diff", "easy")
        if diff not in COW_MULTS or bet < 1:
            return web.json_response({"ok": False, "error": "Неверные параметры"})
        async with pool.acquire() as c:
            row = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            if row["stars"] < bet:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
        cow_sessions[uid] = {"bet": bet, "diff": diff, "step": 0}
        return web.json_response({"ok": True, "stars": round(upd["stars"], 2), "step": 0, "mult": 1.0})

    sess = cow_sessions.get(uid)
    if not sess:
        return web.json_response({"ok": False, "error": "Игра не начата"})

    if act == "step":
        diff = sess["diff"]
        win_prob = COW_SAFE[diff] / COW_TOTAL[diff]
        alive = random.random() < win_prob
        if not alive:
            del cow_sessions[uid]
            return web.json_response({"ok": True, "alive": False, "step": sess["step"] + 1})
        sess["step"] += 1
        mult = COW_MULTS[diff][sess["step"] - 1]
        if sess["step"] >= len(COW_MULTS[diff]):
            win_amt = round(sess["bet"] * mult, 2)
            del cow_sessions[uid]
            async with pool.acquire() as c:
                row = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars, first_name", win_amt, uid)
            await add_drop(row["first_name"], f"{win_amt} ⭐ в Коровке")
            return web.json_response({"ok": True, "alive": True, "finished": True, "win": win_amt, "stars": round(row["stars"], 2)})
        return web.json_response({"ok": True, "alive": True, "step": sess["step"], "mult": mult, "win": round(sess["bet"] * mult, 2)})

    if act == "cashout":
        if sess["step"] < 1:
            return web.json_response({"ok": False, "error": "Сделайте хотя бы 1 шаг"})
        mult = COW_MULTS[sess["diff"]][sess["step"] - 1]
        win_amt = round(sess["bet"] * mult, 2)
        del cow_sessions[uid]
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars, first_name", win_amt, uid)
        await add_drop(row["first_name"], f"{win_amt} ⭐ в Коровке")
        return web.json_response({"ok": True, "win": win_amt, "stars": round(row["stars"], 2)})

async def api_crash(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    act = body.get("action")
    if act == "start":
        bet = float(body.get("bet", 1))
        if bet < 1:
            return web.json_response({"ok": False, "error": "Ставка от 1 ⭐"})
        async with pool.acquire() as c:
            row = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
            if row["stars"] < bet:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
            upd = await c.fetchrow("SELECT stars FROM users WHERE user_id=$1", uid)
        r = random.random()
        crash_at = 1.0 if r < 0.08 else round(min(25.0, 0.94 / (1.0 - r)), 2)
        crash_sessions[uid] = {"bet": bet, "crash_at": crash_at}
        return web.json_response({"ok": True, "crash_at": crash_at, "stars": round(upd["stars"], 2)})

    if act == "cashout":
        sess = crash_sessions.pop(uid, None)
        mult = float(body.get("mult", 1.0))
        if not sess or mult > sess["crash_at"] or mult < 1.05:
            return web.json_response({"ok": False, "error": "Ракета уже взорвалась!"})
        win_amt = round(sess["bet"] * mult, 2)
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars, first_name", win_amt, uid)
        await add_drop(row["first_name"], f"{win_amt} ⭐ в Ракете")
        return web.json_response({"ok": True, "win": win_amt, "stars": round(row["stars"], 2)})

async def api_pvp(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    act = body.get("action", "state")
    now = int(time.time())

    if pvp_round["ends_at"] > 0 and now >= pvp_round["ends_at"] and len(pvp_round["bets"]) >= 2:
        total = sum(b["amount"] for b in pvp_round["bets"])
        win_ticket = random.uniform(0, total)
        acc = 0.0
        winner = pvp_round["bets"][0]
        stop_deg = 0
        for b in pvp_round["bets"]:
            start_deg = (acc / total) * 360
            acc += b["amount"]
            end_deg = (acc / total) * 360
            if win_ticket <= acc:
                winner = b
                stop_deg = round(random.uniform(start_deg + 2, max(start_deg + 3, end_deg - 2)), 1)
                break
        prize = round(total * 0.9, 2)
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", prize, winner["uid"])
        await add_drop(winner["name"], f"{prize} ⭐ на PvP Арене")
        pvp_round["last_result"] = {"round": pvp_round["id"], "winner": winner["name"], "prize": prize, "stop_deg": stop_deg, "bets": list(pvp_round["bets"])}
        pvp_round["id"] += 1
        pvp_round["bets"] = []
        pvp_round["ends_at"] = 0

    if act == "bet":
        amt = float(body.get("amount", 1))
        if amt < 1:
            return web.json_response({"ok": False, "error": "Ставка от 1 ⭐"})
        async with pool.acquire() as c:
            row = await c.fetchrow("SELECT stars, first_name FROM users WHERE user_id=$1", uid)
            if row["stars"] < amt:
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", amt, uid)
        colors = ["#ff3b5c", "#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]
        existing = next((b for b in pvp_round["bets"] if b["uid"] == uid), None)
        if existing:
            existing["amount"] = round(existing["amount"] + amt, 2)
        else:
            pvp_round["bets"].append({"uid": uid, "name": row["first_name"][:12], "amount": amt, "color": colors[len(pvp_round["bets"]) % len(colors)]})
        if len(pvp_round["bets"]) >= 2 and pvp_round["ends_at"] == 0:
            pvp_round["ends_at"] = now + 20

    async with pool.acquire() as c:
        st = await c.fetchval("SELECT stars FROM users WHERE user_id=$1", uid)
    return web.json_response({"ok": True, "pvp": pvp_round, "now": now, "stars": round(st, 2)})

async def api_profile_actions(request):
    body = await request.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "error": "auth"}, status=401)
    uid = int(u["id"])
    act = body.get("action")
    now = int(time.time())

    async with pool.acquire() as c:
        if act == "promo":
            code = body.get("code", "").strip().upper()
            p = await c.fetchrow("SELECT * FROM promos WHERE code=$1 AND uses_left>0", code)
            if not p:
                return web.json_response({"ok": False, "error": "Промокод не найден или закончился"})
            used = await c.fetchval("SELECT 1 FROM promo_uses WHERE user_id=$1 AND code=$2", uid, code)
            if used:
                return web.json_response({"ok": False, "error": "Вы уже активировали этот промокод"})
            await c.execute("INSERT INTO promo_uses (user_id, code) VALUES ($1,$2)", uid, code)
            await c.execute("UPDATE promos SET uses_left=uses_left-1 WHERE code=$1", code)
            row = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars", p["reward"], uid)
            return web.json_response({"ok": True, "reward": p["reward"], "stars": round(row["stars"], 2)})

        if act == "exchange":
            direction = body.get("dir")
            amt = float(body.get("amount", 0))
            if amt < 1:
                return web.json_response({"ok": False, "error": "Минимум 1"})
            row = await c.fetchrow("SELECT stars, rub FROM users WHERE user_id=$1", uid)
            if direction == "s2r":
                if row["stars"] < amt:
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                got = round(amt * 1.5, 2)
                upd = await c.fetchrow("UPDATE users SET stars=stars-$1, rub=rub+$2 WHERE user_id=$3 RETURNING stars, rub", amt, got, uid)
            else:
                if row["rub"] < amt:
                    return web.json_response({"ok": False, "error": "Недостаточно рублей"})
                got = round(amt / 1.5, 2)
                upd = await c.fetchrow("UPDATE users SET rub=rub-$1, stars=stars+$2 WHERE user_id=$3 RETURNING stars, rub", amt, got, uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2), "rub": round(upd["rub"], 2)})

        if act == "advent":
            row = await c.fetchrow("SELECT advent_day, advent_last, first_name FROM users WHERE user_id=$1", uid)
            if row["advent_day"] >= 14 or (now - row["advent_last"]) < 82800:
                return web.json_response({"ok": False, "error": "Сегодняшняя награда уже получена"})
            day = row["advent_day"] + 1
            rew = ADVENT_REWARDS[day - 1]
            if rew["type"] == "stars":
                await c.execute("UPDATE users SET stars=stars+$1, advent_day=$2, advent_last=$3 WHERE user_id=$4", rew["val"], day, now, uid)
            elif rew["type"] == "rub":
                await c.execute("UPDATE users SET rub=rub+$1, advent_day=$2, advent_last=$3 WHERE user_id=$4", rew["val"], day, now, uid)
            else:
                await c.execute("INSERT INTO inventory (user_id, item_key, created_at) VALUES ($1,$2,$3)", uid, rew["val"], now)
                await c.execute("UPDATE users SET advent_day=$1, advent_last=$2 WHERE user_id=$3", day, now, uid)
            upd = await c.fetchrow("SELECT stars, rub FROM users WHERE user_id=$1", uid)
            return web.json_response({"ok": True, "day": day, "label": rew["label"], "stars": round(upd["stars"], 2), "rub": round(upd["rub"], 2)})

        if act == "task":
            tid = int(body.get("task_id", 0))
            t = await c.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
            if not t:
                return web.json_response({"ok": False, "error": "Задание не найдено"})
            if await c.fetchval("SELECT 1 FROM task_uses WHERE user_id=$1 AND task_id=$2", uid, tid):
                return web.json_response({"ok": False, "error": "Уже выполнено"})
            if not await check_sub(uid, t["channel"]):
                return web.json_response({"ok": False, "error": f"Вы не подписаны на {t['channel']}"})
            await c.execute("INSERT INTO task_uses (user_id, task_id) VALUES ($1,$2)", uid, tid)
            upd = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars", t["reward"], uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})

        if act == "sell_item":
            inv_id = int(body.get("inv_id", 0))
            inv = await c.fetchrow("DELETE FROM inventory WHERE id=$1 AND user_id=$2 AND status='owned' RETURNING item_key", inv_id, uid)
            if not inv:
                return web.json_response({"ok": False, "error": "Предмет не найден"})
            price = ITEMS_DB[inv["item_key"]]["price"]
            upd = await c.fetchrow("UPDATE users SET stars=stars+$1 WHERE user_id=$2 RETURNING stars", price, uid)
            return web.json_response({"ok": True, "stars": round(upd["stars"], 2)})

        if act == "withdraw_item":
            inv_id = int(body.get("inv_id", 0))
            inv = await c.fetchrow("SELECT item_key FROM inventory WHERE id=$1 AND user_id=$2 AND status='owned'", inv_id, uid)
            if not inv:
                return web.json_response({"ok": False, "error": "Предмет не найден"})
            it = ITEMS_DB[inv["item_key"]]
            if it["nft"]:
                link = await bot.create_invoice_link(
                    title=f"Комиссия за вывод {it['name']}",
                    description=f"Оплата комиссии {NFT_FEE_XTR} Telegram Stars для вывода NFT",
                    payload=f"nftfee:{inv_id}",
                    provider_token="",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=NFT_FEE_XTR)]
                )
                return web.json_response({"ok": True, "invoice": link})
            await c.execute("UPDATE inventory SET status='withdrawn' WHERE id=$1", inv_id)
            try:
                await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД ПОДАРКА</b>\nИгрок: @{u.get('username') or uid} (<code>{uid}</code>)\nПодарок: {it['emoji']} {it['name']}")
            except Exception:
                pass
            return web.json_response({"ok": True, "withdrawn": True})

        if act == "invoice":
            amt = max(1, int(body.get("amount", 10)))
            bonus = min(10, amt // 10)
            link = await bot.create_invoice_link(
                title=f"Пополнение {amt} ⭐ (+{bonus} ⭐ бонус)",
                description=f"Зачисление {amt + bonus} звёзд на баланс StarUp",
                payload=f"topup:{amt}",
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label=f"{amt} Stars", amount=amt)]
            )
            return web.json_response({"ok": True, "invoice": link})

async def ton_watcher():
    await asyncio.sleep(5)
    url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=15"
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=15) as r:
                    data = await r.json()
                    for tx in data.get("result", []):
                        h = tx.get("transaction_id", {}).get("hash")
                        in_msg = tx.get("in_msg", {})
                        val = int(in_msg.get("value", 0))
                        msg = str(in_msg.get("message", "")).strip().lower()
                        if h and val > 0 and msg.startswith("star") and msg[4:].isdigit():
                            uid = int(msg[4:])
                            stars_add = round((val / 1e9) * TON_RATE_STARS, 2)
                            if stars_add >= 0.5:
                                async with pool.acquire() as c:
                                    exists = await c.fetchval("SELECT 1 FROM ton_tx WHERE tx_hash=$1", h)
                                    if not exists:
                                        await ensure_user(uid)
                                        await c.execute("INSERT INTO ton_tx (tx_hash, user_id, stars) VALUES ($1,$2,$3)", h, uid, stars_add)
                                        await c.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", stars_add, uid)
                                        try:
                                            await bot.send_message(uid, f"💎 Пополнение TON зачислено: <b>+{stars_add} ⭐</b>!")
                                        except Exception:
                                            pass
        except Exception:
            pass
        await asyncio.sleep(25)

async def serve_app(request):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(request):
    data = await request.json()
    await dp.feed_webhook_update(bot, data)
    return web.Response(text="ok")

async def on_startup(app):
    await init_db()
    if RENDER_URL:
        await bot.set_webhook(f"{RENDER_URL}/webhook", secret_token=WEBHOOK_SECRET, drop_pending_updates=True)
    asyncio.create_task(ton_watcher())

def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_get("/", lambda r: web.Response(text="StarUp Live"))
    app.router.add_get("/app", serve_app)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_post("/api/auth", api_auth)
    app.router.add_post("/api/case", api_case)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/crash", api_crash)
    app.router.add_post("/api/pvp", api_pvp)
    app.router.add_post("/api/action", api_profile_actions)
    web.run_app(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

if __name__ == "__main__":
    main()
