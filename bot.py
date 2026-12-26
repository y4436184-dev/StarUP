import os, json, hmac, hashlib, time, random, asyncio, logging
from urllib.parse import parse_qsl
from aiohttp import web, ClientSession
import asyncpg
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, LabeledPrice, PreCheckoutQuery

logging.basicConfig(level=logging.INFO)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret_77")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEL9v1mB2x7_sample_sticker_id")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
pool = None

GIFTS = {
    "bear": {"name": "🧸 Мишка", "price": 15, "nft": False},
    "heart": {"name": "💝 Сердце", "price": 15, "nft": False},
    "rose": {"name": "🌹 Роза", "price": 25, "nft": False},
    "gift": {"name": "🎁 Подарок", "price": 25, "nft": False},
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
    "free": {"cost": 0, "curr": "stars", "items": [("1 ⭐", 1, "stars", 45), ("2 ⭐", 2, "stars", 30), ("3 ⭐", 3, "stars", 15), ("5 ⭐", 5, "stars", 8), ("bear", 15, "gift", 2)]},
    "farm": {"cost": 1, "curr": "stars", "items": [("0 ⭐", 0, "stars", 34), ("1 ⭐", 1, "stars", 40), ("2 ⭐", 2, "stars", 19), ("3 ⭐", 3, "stars", 5), ("5 ⭐", 5, "stars", 2)]},
    "rub": {"cost": 15, "curr": "rub", "items": [("5 ₽", 5, "rub", 42), ("15 ₽", 15, "rub", 33), ("30 ₽", 30, "rub", 17), ("75 ₽", 75, "rub", 5), ("bear", 15, "gift", 3)]},
    "ton": {"cost": 10, "curr": "stars", "items": [("4 ⭐", 4, "stars", 44), ("10 ⭐", 10, "stars", 30), ("bear", 15, "gift", 16), ("rose", 25, "gift", 7.5), ("rocket", 50, "gift", 2), ("diamond", 100, "gift", 0.5)]},
    "giftbox": {"cost": 15, "curr": "stars", "items": [("5 ⭐", 5, "stars", 40), ("bear", 15, "gift", 30), ("heart", 15, "gift", 15), ("rose", 25, "gift", 10), ("cake", 50, "gift", 4), ("trophy", 100, "gift", 1)]},
    "nft": {"cost": 50, "curr": "stars", "items": [("10 ⭐", 10, "stars", 35), ("15 ⭐", 15, "stars", 40), ("20 ⭐", 20, "stars", 15), ("lolpop", 150, "gift", 5), ("calendar", 180, "gift", 3), ("watch", 550, "gift", 1.5), ("cap", 2500, "gift", 0.5)]},
    "durov": {"cost": 150, "curr": "stars", "items": [("35 ⭐", 35, "stars", 42), ("75 ⭐", 75, "stars", 32), ("trophy", 100, "gift", 14), ("tophat", 350, "gift", 7), ("signet", 750, "gift", 3.5), ("cap", 2500, "gift", 1.5)]},
    "pepe": {"cost": 500, "curr": "stars", "items": [("120 ⭐", 120, "stars", 45), ("250 ⭐", 250, "stars", 30), ("watch", 550, "gift", 13), ("cigar", 1100, "gift", 7), ("cap", 2500, "gift", 4), ("pepe", 8500, "gift", 1)]},
}

ADVENT_REWARDS = [
    ("stars", 1, "1 ⭐"), ("rub", 3, "3 ₽"), ("stars", 2, "2 ⭐"), ("rub", 5, "5 ₽"),
    ("stars", 3, "3 ⭐"), ("rub", 10, "10 ₽"), ("stars", 5, "5 ⭐"), ("rub", 15, "15 ₽"),
    ("stars", 7, "7 ⭐"), ("rub", 20, "20 ₽"), ("stars", 10, "10 ⭐"), ("rub", 30, "30 ₽"),
    ("stars", 12, "12 ⭐"), ("bear", 15, "🧸 Мишка")
]

COW_LEVELS = {
    "easy": {"lanes": 4, "mults": [1.22, 1.55, 2.0, 2.6, 3.4, 4.5, 6.0]},
    "med": {"lanes": 3, "mults": [1.38, 1.95, 2.8, 4.1, 6.0, 8.8, 13.0]},
    "hard": {"lanes": 2, "mults": [1.85, 3.5, 6.8, 13.0, 25.0, 48.0, 90.0]},
}

pvp_room = {"players": [], "pot": 0, "end_ts": 0, "last_winner": None}
cow_sessions = {}
rocket_sessions = {}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                stars DOUBLE PRECISION DEFAULT 0,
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
                gift_key TEXT,
                created_at BIGINT
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT,
                channel TEXT,
                url TEXT,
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
                item_name TEXT,
                ts BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_txs (
                tx_hash TEXT PRIMARY KEY
            );
        """)
        cnt = await conn.fetchval("SELECT COUNT(*) FROM tasks")
        if cnt == 0:
            await conn.execute(
                "INSERT INTO tasks (title, channel, url, reward) VALUES ($1, $2, $3, $4)",
                "Подписка на @COHOCTbKANAL", "@COHOCTbKANAL", "https://t.me/COHOCTbKANAL", 1.0
            )

def verify_init_data(init_data: str):
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = parsed.pop("hash", "")
        data_check = chr(10).join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, data_check.encode(), hashlib.sha256).hexdigest()
        if calc_hash != hash_val:
            return None
        return json.loads(parsed.get("user", "{}"))
    except Exception:
        return None

async def add_drop(conn, name: str, item: str):
    now = int(time.time())
    await conn.execute("INSERT INTO drops (user_name, item_name, ts) VALUES ($1, $2, $3)", name, item, now)
    await conn.execute("DELETE FROM drops WHERE id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10)")

async def ensure_user(conn, uid: int, username: str = "", first_name: str = "Игрок"):
    row = await conn.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
    if not row:
        await conn.execute("INSERT INTO users (user_id, username, first_name) VALUES ($1, $2, $3)", uid, username, first_name)
        row = await conn.fetchrow("SELECT * FROM users WHERE user_id=$1", uid)
    return row

@dp.message(CommandStart())
async def cmd_start(m: types.Message):
    parts = (m.text or "").split()
    ref_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    async with pool.acquire() as conn:
        exists = await conn.fetchrow("SELECT user_id FROM users WHERE user_id=$1", m.from_user.id)
        await ensure_user(conn, m.from_user.id, m.from_user.username or "", m.from_user.first_name or "Игрок")
        if not exists and ref_id and ref_id != m.from_user.id:
            await conn.execute("UPDATE users SET ref_by=$1 WHERE user_id=$2", ref_id, m.from_user.id)
            await conn.execute("UPDATE users SET refs_count=refs_count+1, stars=stars+1 WHERE user_id=$1", ref_id)
    try:
        if START_STICKER and not START_STICKER.endswith("sample_sticker_id"):
            await m.answer_sticker(START_STICKER)
    except Exception:
        pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=f"{RENDER_URL}/app"))],
        [InlineKeyboardButton(text="📢 Наш канал", url="https://t.me/COHOCTbKANAL")]
    ])
    welcome = (
        f"👋 Привет, <b>{m.from_user.first_name}</b>!" + chr(10) + chr(10)
        + "Добро пожаловать в <b>StarUp</b> — открывай кейсы, играй в Коровку, Ракету, Апгрейд и PvP Арену!" + chr(10)
        + "🎁 Вывод подарков и NFT через <b>@cohoctb</b>"
    )
    await m.answer(welcome, parse_mode="HTML", reply_markup=kb)

@dp.message(Command("id"))
async def cmd_id(m: types.Message):
    await m.answer(f"🆔 Твой ID: <code>{m.from_user.id}</code>" + chr(10) + f"👑 ADMIN_ID: <code>{ADMIN_ID}</code>", parse_mode="HTML")

@dp.message(Command("promo"))
async def cmd_promo(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет прав (твой ID {m.from_user.id} != {ADMIN_ID})")
    parts = (m.text or "").split()
    if len(parts) < 4:
        return await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ КОЛ_ВО</code>" + chr(10) + "Пример: <code>/promo RUBUP 2 50</code>", parse_mode="HTML")
    code = parts[1].upper()
    reward = float(parts[2])
    uses = int(parts[3])
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO promos (code, reward, uses_left) VALUES ($1, $2, $3) ON CONFLICT (code) DO UPDATE SET reward=$2, uses_left=$3",
            code, reward, uses
        )
    await m.answer(f"🎟 Промокод <b>{code}</b> (+{reward} ⭐, активаций: {uses}) создан!", parse_mode="HTML")

@dp.message(Command("give"))
async def cmd_give(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) < 3:
        return await m.answer("Формат: <code>/give USER_ID СУММА</code>", parse_mode="HTML")
    uid, amt = int(parts[1]), float(parts[2])
    async with pool.acquire() as conn:
        await ensure_user(conn, uid)
        await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", amt, uid)
    await m.answer(f"✅ Начислено {amt} ⭐ пользователю {uid}")

@dp.message(Command("addtask"))
async def cmd_addtask(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 4:
        return await m.answer("Формат: <code>/addtask @channel https://t.me/channel Название</code>", parse_mode="HTML")
    _, ch, url, title = parts
    async with pool.acquire() as conn:
        await conn.execute("INSERT INTO tasks (title, channel, url, reward) VALUES ($1, $2, $3, 1.0)", title, ch, url)
    await m.answer(f"✅ Задание «{title}» добавлено!")

@dp.message(F.sticker)
async def on_sticker(m: types.Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker file_id:" + chr(10) + f"<code>{m.sticker.file_id}</code>", parse_mode="HTML")

@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_payment(m: types.Message):
    payload = m.successful_payment.invoice_payload
    amount = m.successful_payment.total_amount
    uid = m.from_user.id
    async with pool.acquire() as conn:
        await ensure_user(conn, uid, m.from_user.username or "", m.from_user.first_name or "Игрок")
        if payload.startswith("topup_"):
            bonus = min(10, amount // 10)
            total = amount + bonus
            await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(total), uid)
            await m.answer(f"✅ Баланс пополнен на <b>{amount} ⭐</b> + бонус <b>{bonus} ⭐</b> = <b>{total} ⭐</b>!", parse_mode="HTML")
        elif payload.startswith("nftfee_"):
            inv_id = int(payload.split("_")[1])
            item = await conn.fetchrow("DELETE FROM inventory WHERE id=$1 AND user_id=$2 RETURNING gift_key", inv_id, uid)
            if item:
                gname = GIFTS.get(item["gift_key"], {}).get("name", item["gift_key"])
                uname = f"@{m.from_user.username}" if m.from_user.username else f"ID {uid}"
                await m.answer(f"✅ Комиссия 25 ⭐ оплачена! Заявка на вывод <b>{gname}</b> создана. Напишите @cohoctb для получения!", parse_mode="HTML")
                try:
                    await bot.send_message(ADMIN_ID, f"💎 ЗАЯВКА НА ВЫВОД NFT (комиссия 25 XTR оплачена): {gname} от {uname} (ID: {uid})")
                except Exception:
                    pass

async def ton_watcher():
    while True:
        await asyncio.sleep(25)
        if not pool:
            continue
        try:
            url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=10"
            async with ClientSession() as s:
                async with s.get(url, timeout=10) as resp:
                    data = await resp.json()
            for tx in data.get("result", []):
                tx_hash = tx.get("transaction_id", {}).get("hash", "")
                in_msg = tx.get("in_msg", {})
                val = int(in_msg.get("value", 0))
                msg = (in_msg.get("message") or "").strip().lower()
                if val > 0 and msg.startswith("star") and msg[4:].isdigit():
                    uid = int(msg[4:])
                    stars_add = round((val / 1e9) * 50, 2)
                    if stars_add >= 1:
                        async with pool.acquire() as conn:
                            done = await conn.fetchval("SELECT 1 FROM ton_txs WHERE tx_hash=$1", tx_hash)
                            if not done:
                                await conn.execute("INSERT INTO ton_txs (tx_hash) VALUES ($1)", tx_hash)
                                await ensure_user(conn, uid)
                                await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", stars_add, uid)
                                try:
                                    await bot.send_message(uid, f"💎 Получен перевод TON! Зачислено <b>+{stars_add} ⭐</b>", parse_mode="HTML")
                                except Exception:
                                    pass
        except Exception:
            pass

async def pvp_loop():
    while True:
        await asyncio.sleep(1)
        now = int(time.time())
        if len(pvp_room["players"]) >= 2 and pvp_room["end_ts"] > 0 and now >= pvp_room["end_ts"]:
            players = pvp_room["players"]
            pot = pvp_room["pot"]
            win_sum = round(pot * 0.9, 2)
            r = random.uniform(0, pot)
            acc = 0
            winner = players[-1]
            win_deg = 0
            for p in players:
                start_deg = (acc / pot) * 360
                acc += p["bet"]
                end_deg = (acc / pot) * 360
                if r <= acc:
                    winner = p
                    win_deg = round((start_deg + end_deg) / 2, 1)
                    break
            pvp_room["last_winner"] = {"name": winner["name"], "win": win_sum, "deg": win_deg, "ts": now}
            pvp_room["players"] = []
            pvp_room["pot"] = 0
            pvp_room["end_ts"] = 0
            if pool:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", win_sum, winner["uid"])
                    await add_drop(conn, winner["name"], f"⚔️ PvP +{win_sum} ⭐")

async def api_state(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"}, status=401)
    uid = u["id"]
    now = int(time.time())
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid, u.get("username", ""), u.get("first_name", "Игрок"))
        inv = await conn.fetch("SELECT id, gift_key FROM inventory WHERE user_id=$1 ORDER BY id DESC", uid)
        tasks = await conn.fetch("SELECT * FROM tasks ORDER BY id ASC")
        done_ids = {r["task_id"] for r in await conn.fetch("SELECT task_id FROM user_tasks WHERE user_id=$1", uid)}
        drops = await conn.fetch("SELECT user_name, item_name FROM drops WHERE ts > $1 ORDER BY id DESC LIMIT 10", now - 86400)
    inv_list = [{"id": r["id"], "key": r["gift_key"], **GIFTS.get(r["gift_key"], {"name": r["gift_key"], "price": 10, "nft": False})} for r in inv]
    task_list = [{"id": t["id"], "title": t["title"], "url": t["url"], "reward": t["reward"], "done": t["id"] in done_ids} for t in tasks]
    return web.json_response({
        "ok": True,
        "user": {
            "id": uid, "name": row["first_name"], "stars": round(row["stars"], 2), "rub": round(row["rub"], 2),
            "refs": row["refs_count"], "free_cd": max(0, 86400 - (now - row["last_free"])),
            "advent_day": row["advent_day"], "advent_cd": max(0, 86400 - (now - row["last_advent"]))
        },
        "inventory": inv_list,
        "tasks": task_list,
        "drops": [{"user": d["user_name"], "item": d["item_name"]} for d in drops],
        "pvp": pvp_room,
        "gifts": GIFTS,
        "ton_wallet": TON_WALLET
    })

async def api_case(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    cid = body.get("case", "farm")
    if cid not in CASES:
        return web.json_response({"ok": False, "err": "bad case"})
    c = CASES[cid]
    now = int(time.time())
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if cid == "free":
            sub = await conn.fetchval("SELECT 1 FROM user_tasks WHERE user_id=$1 AND task_id=1", uid)
            if not sub:
                return web.json_response({"ok": False, "err": "Сначала подпишись на @COHOCTbKANAL во вкладке Задания!"})
            if now - row["last_free"] < 86400:
                return web.json_response({"ok": False, "err": "Бесплатный кейс доступен раз в 24 часа"})
            await conn.execute("UPDATE users SET last_free=$1 WHERE user_id=$2", now, uid)
        else:
            col = "stars" if c["curr"] == "stars" else "rub"
            if row[col] < c["cost"]:
                return web.json_response({"ok": False, "err": "Недостаточно средств"})
            await conn.execute(f"UPDATE users SET {col}={col}-$1 WHERE user_id=$2", float(c["cost"]), uid)
        weights = [x[3] for x in c["items"]]
        win = random.choices(c["items"], weights=weights, k=1)[0]
        label, val, wtype, _ = win
        if wtype == "stars":
            if val > 0:
                await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(val), uid)
                await add_drop(conn, row["first_name"], label)
        elif wtype == "rub":
            await conn.execute("UPDATE users SET rub=rub+$1 WHERE user_id=$2", float(val), uid)
            await add_drop(conn, row["first_name"], label)
        elif wtype == "gift":
            await conn.execute("INSERT INTO inventory (user_id, gift_key, created_at) VALUES ($1, $2, $3)", uid, label, now)
            label = GIFTS[label]["name"]
            await add_drop(conn, row["first_name"], label)
    return web.json_response({"ok": True, "win_label": label, "win_type": wtype, "win_val": val})

async def api_upgrade(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    inv_id = body.get("inv_id")
    bet = float(body.get("bet", 0))
    target_gift = body.get("target_gift")
    mult = float(body.get("mult", 2.0))
    now = int(time.time())
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if inv_id:
            item = await conn.fetchrow("DELETE FROM inventory WHERE id=$1 AND user_id=$2 RETURNING gift_key", int(inv_id), uid)
            if not item:
                return web.json_response({"ok": False, "err": "Предмет не найден"})
            bet = float(GIFTS[item["gift_key"]]["price"])
        else:
            if bet < 1 or row["stars"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await conn.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
        if target_gift and target_gift in GIFTS:
            target_val = float(GIFTS[target_gift]["price"])
        else:
            target_gift = None
            target_val = round(bet * mult, 2)
        if target_val <= bet:
            return web.json_response({"ok": False, "err": "Цель должна быть дороже ставки"})
        chance = min(85.0, max(1.0, round((bet / target_val) * 88.0, 2)))
        roll = round(random.uniform(0, 100), 2)
        won = roll <= chance
        if won:
            if target_gift:
                await conn.execute("INSERT INTO inventory (user_id, gift_key, created_at) VALUES ($1, $2, $3)", uid, target_gift, now)
                res_name = GIFTS[target_gift]["name"]
            else:
                await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", target_val, uid)
                res_name = f"{target_val} ⭐"
            await add_drop(conn, row["first_name"], f"⚡ {res_name}")
        else:
            res_name = "Неудача"
    return web.json_response({"ok": True, "won": won, "chance": chance, "roll": roll, "result": res_name})

async def api_cow(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = body.get("act")
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if act == "start":
            bet = float(body.get("bet", 1))
            diff = body.get("diff", "easy")
            if diff not in COW_LEVELS or bet < 1 or row["stars"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await conn.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
            cow_sessions[uid] = {"bet": bet, "diff": diff, "step": 0}
            return web.json_response({"ok": True, "step": 0, "mult": 1.0})
        elif act == "step":
            sess = cow_sessions.get(uid)
            if not sess:
                return web.json_response({"ok": False, "err": "Игра не начата"})
            cfg = COW_LEVELS[sess["diff"]]
            car_lane = random.randint(0, cfg["lanes"] - 1)
            chosen = int(body.get("lane", 0))
            if chosen == car_lane:
                del cow_sessions[uid]
                return web.json_response({"ok": True, "crash": True, "car_lane": car_lane})
            sess["step"] += 1
            mult = cfg["mults"][min(sess["step"] - 1, len(cfg["mults"]) - 1)]
            if sess["step"] >= len(cfg["mults"]):
                win = round(sess["bet"] * mult, 2)
                del cow_sessions[uid]
                await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", win, uid)
                await add_drop(conn, row["first_name"], f"🐮 Коровка +{win} ⭐")
                return web.json_response({"ok": True, "crash": False, "car_lane": car_lane, "finished": True, "win": win})
            return web.json_response({"ok": True, "crash": False, "car_lane": car_lane, "step": sess["step"], "mult": mult})
        elif act == "cashout":
            sess = cow_sessions.pop(uid, None)
            if not sess or sess["step"] == 0:
                return web.json_response({"ok": False})
            cfg = COW_LEVELS[sess["diff"]]
            mult = cfg["mults"][sess["step"] - 1]
            win = round(sess["bet"] * mult, 2)
            await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", win, uid)
            await add_drop(conn, row["first_name"], f"🐮 Коровка +{win} ⭐")
            return web.json_response({"ok": True, "win": win})
    return web.json_response({"ok": False})

async def api_rocket(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    act = body.get("act")
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if act == "start":
            bet = float(body.get("bet", 1))
            if bet < 1 or row["stars"] < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await conn.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
            r = random.random()
            crash_at = 1.0 if r < 0.08 else round(min(25.0, 0.92 / (1.0 - r)), 2)
            rocket_sessions[uid] = {"bet": bet, "crash": crash_at}
            return web.json_response({"ok": True, "crash": crash_at})
        elif act == "cashout":
            sess = rocket_sessions.pop(uid, None)
            mult = float(body.get("mult", 1.0))
            if not sess or mult > sess["crash"]:
                return web.json_response({"ok": False, "err": "Ракета уже взорвалась"})
            win = round(sess["bet"] * mult, 2)
            await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", win, uid)
            await add_drop(conn, row["first_name"], f"🚀 Ракета x{mult} (+{win} ⭐)")
            return web.json_response({"ok": True, "win": win})
    return web.json_response({"ok": False})

async def api_pvp(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    bet = float(body.get("bet", 2))
    if bet < 1:
        return web.json_response({"ok": False, "err": "Минимум 1 ⭐"})
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if row["stars"] < bet:
            return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
        await conn.execute("UPDATE users SET stars=stars-$1 WHERE user_id=$2", bet, uid)
    found = next((p for p in pvp_room["players"] if p["uid"] == uid), None)
    if found:
        found["bet"] += bet
    else:
        colors = ["#ff4757", "#2ed573", "#1e90ff", "#ffa502", "#a55eea", "#ff6b81"]
        pvp_room["players"].append({"uid": uid, "name": row["first_name"], "bet": bet, "color": colors[len(pvp_room["players"]) % len(colors)]})
    pvp_room["pot"] = round(pvp_room["pot"] + bet, 2)
    if len(pvp_room["players"]) >= 2 and pvp_room["end_ts"] == 0:
        pvp_room["end_ts"] = int(time.time()) + 20
    return web.json_response({"ok": True, "pvp": pvp_room})

async def api_task_check(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    tid = int(body.get("task_id", 0))
    async with pool.acquire() as conn:
        task = await conn.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
        if not task:
            return web.json_response({"ok": False})
        done = await conn.fetchval("SELECT 1 FROM user_tasks WHERE user_id=$1 AND task_id=$2", uid, tid)
        if done:
            return web.json_response({"ok": False, "err": "Уже выполнено"})
        try:
            member = await bot.get_chat_member(task["channel"], uid)
            if member.status in ("left", "kicked"):
                return web.json_response({"ok": False, "err": "Подписка не найдена"})
        except Exception:
            return web.json_response({"ok": False, "err": "Не удалось проверить подписку"})
        await conn.execute("INSERT INTO user_tasks (user_id, task_id) VALUES ($1, $2)", uid, tid)
        await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(task["reward"]), uid)
    return web.json_response({"ok": True})

async def api_promo(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    code = (body.get("code") or "").strip().upper()
    async with pool.acquire() as conn:
        p = await conn.fetchrow("SELECT * FROM promos WHERE code=$1", code)
        if not p or p["uses_left"] <= 0:
            return web.json_response({"ok": False, "err": "Промокод недействителен или закончился"})
        used = await conn.fetchval("SELECT 1 FROM user_promos WHERE user_id=$1 AND code=$2", uid, code)
        if used:
            return web.json_response({"ok": False, "err": "Вы уже активировали этот код"})
        await conn.execute("INSERT INTO user_promos (user_id, code) VALUES ($1, $2)", uid, code)
        await conn.execute("UPDATE promos SET uses_left=uses_left-1 WHERE code=$1", code)
        await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(p["reward"]), uid)
    return web.json_response({"ok": True, "reward": p["reward"]})

async def api_advent(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    now = int(time.time())
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if now - row["last_advent"] < 86400:
            return web.json_response({"ok": False, "err": "Следующая награда будет доступна через 24 часа"})
        day = row["advent_day"] % len(ADVENT_REWARDS)
        rtype, val, label = ADVENT_REWARDS[day]
        await conn.execute("UPDATE users SET advent_day=advent_day+1, last_advent=$1 WHERE user_id=$2", now, uid)
        if rtype == "stars":
            await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(val), uid)
        elif rtype == "rub":
            await conn.execute("UPDATE users SET rub=rub+$1 WHERE user_id=$2", float(val), uid)
        else:
            await conn.execute("INSERT INTO inventory (user_id, gift_key, created_at) VALUES ($1, $2, $3)", uid, rtype, now)
    return web.json_response({"ok": True, "label": label})

async def api_exchange(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    direction = body.get("dir", "s2r")
    amt = float(body.get("amount", 0))
    if amt < 1:
        return web.json_response({"ok": False, "err": "Минимум 1"})
    async with pool.acquire() as conn:
        row = await ensure_user(conn, uid)
        if direction == "s2r":
            if row["stars"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            rub_add = round(amt * 1.5, 2)
            await conn.execute("UPDATE users SET stars=stars-$1, rub=rub+$2 WHERE user_id=$3", amt, rub_add, uid)
        else:
            if row["rub"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно рублей"})
            stars_add = round(amt / 1.5, 2)
            await conn.execute("UPDATE users SET rub=rub-$1, stars=stars+$2 WHERE user_id=$3", amt, stars_add, uid)
    return web.json_response({"ok": True})

async def api_inv_action(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    inv_id = int(body.get("inv_id", 0))
    act = body.get("act", "sell")
    async with pool.acquire() as conn:
        item = await conn.fetchrow("SELECT * FROM inventory WHERE id=$1 AND user_id=$2", inv_id, uid)
        if not item:
            return web.json_response({"ok": False, "err": "Предмет не найден"})
        g = GIFTS.get(item["gift_key"], {"name": item["gift_key"], "price": 10, "nft": False})
        if act == "sell":
            await conn.execute("DELETE FROM inventory WHERE id=$1", inv_id)
            await conn.execute("UPDATE users SET stars=stars+$1 WHERE user_id=$2", float(g["price"]), uid)
            return web.json_response({"ok": True, "sold": g["price"]})
        elif act == "withdraw":
            if g.get("nft"):
                link = await bot.create_invoice_link(
                    title="Комиссия за вывод NFT",
                    description=f"Вывод {g['name']} через @cohoctb",
                    payload=f"nftfee_{inv_id}",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия NFT", amount=25)]
                )
                return web.json_response({"ok": True, "invoice": link})
            await conn.execute("DELETE FROM inventory WHERE id=$1", inv_id)
            uname = f"@{u.get('username')}" if u.get("username") else f"ID {uid}"
            try:
                await bot.send_message(ADMIN_ID, f"🎁 ЗАЯВКА НА ВЫВОД ПОДАРКА: {g['name']} от {uname} (ID: {uid})")
            except Exception:
                pass
            return web.json_response({"ok": True, "withdrawn": g["name"]})
    return web.json_response({"ok": False})

async def api_invoice(req):
    body = await req.json()
    u = verify_init_data(body.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    stars = max(1, int(body.get("stars", 10)))
    link = await bot.create_invoice_link(
        title=f"Пополнение {stars} ⭐",
        description=f"Зачисление {stars} ⭐ + бонус на баланс StarUp",
        payload=f"topup_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} Stars", amount=stars)]
    )
    return web.json_response({"ok": True, "invoice": link})

async def serve_app(req):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(req):
    data = await req.json()
    await dp.feed_webhook_update(bot, data)
    return web.Response(text="ok")

async def on_startup(app):
    await init_db()
    if RENDER_URL:
        await bot.set_webhook(f"{RENDER_URL}/webhook", secret_token=WEBHOOK_SECRET, drop_pending_updates=True)
    asyncio.create_task(ton_watcher())
    asyncio.create_task(pvp_loop())

def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_get("/", lambda r: web.Response(text="StarUp Live"))
    app.router.add_get("/app", serve_app)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/case", api_case)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/rocket", api_rocket)
    app.router.add_post("/api/pvp", api_pvp)
    app.router.add_post("/api/task_check", api_task_check)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/advent", api_advent)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/inv_action", api_inv_action)
    app.router.add_post("/api/invoice", api_invoice)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", 8080)))

if __name__ == "__main__":
    main()
