import os, time, json, hmac, hashlib, random, asyncio, logging
from urllib.parse import parse_qsl
import aiohttp, asyncpg
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, PreCheckoutQuery, LabeledPrice, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties
from aiohttp import web

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_secret_key")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
OWNER_USER = "@cohoctb"
REQ_CHANNEL = "@COHOCTbKANAL"
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEL5_FmX7z9a8X7-example")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()
pool = None

ITEMS = {
    "s1": {"name": "1 Star", "val": 1, "icon": "⭐", "type": "star"},
    "s2": {"name": "2 Stars", "val": 2, "icon": "⭐", "type": "star"},
    "s3": {"name": "3 Stars", "val": 3, "icon": "⭐", "type": "star"},
    "s5": {"name": "5 Stars", "val": 5, "icon": "🌟", "type": "star"},
    "s10": {"name": "10 Stars", "val": 10, "icon": "🌟", "type": "star"},
    "s15": {"name": "15 Stars", "val": 15, "icon": "✨", "type": "star"},
    "r5": {"name": "5 Rub", "val": 5, "icon": "💵", "type": "rub"},
    "r15": {"name": "15 Rub", "val": 15, "icon": "💵", "type": "rub"},
    "r30": {"name": "30 Rub", "val": 30, "icon": "💸", "type": "rub"},
    "bear": {"name": "Bear Gift", "val": 15, "icon": "🧸", "type": "gift"},
    "heart": {"name": "Heart Gift", "val": 15, "icon": "💝", "type": "gift"},
    "rose": {"name": "Rose Gift", "val": 25, "icon": "🌹", "type": "gift"},
    "cake": {"name": "Cake Gift", "val": 50, "icon": "🎂", "type": "gift"},
    "ring": {"name": "Ring Gift", "val": 100, "icon": "💍", "type": "gift"},
    "nft_lol": {"name": "Lol Pop NFT", "val": 150, "icon": "🍭", "type": "nft"},
    "nft_hat": {"name": "Top Hat NFT", "val": 350, "icon": "🎩", "type": "nft"},
    "nft_watch": {"name": "Swiss Watch NFT", "val": 550, "icon": "⌚", "type": "nft"},
    "nft_cap": {"name": "Durov Cap NFT", "val": 2500, "icon": "🧢", "type": "nft"},
    "nft_pepe": {"name": "Plush Pepe NFT", "val": 8500, "icon": "🐸", "type": "nft"},
}

CASES = {
    "free": {"name": "Free Daily", "cost": 0, "cur": "star", "pool": [("s1", 50), ("s2", 30), ("s3", 15), ("s5", 4), ("bear", 1)]},
    "farm": {"name": "Farm Case", "cost": 1, "cur": "star", "pool": [("s1", 45), ("s2", 20), ("s3", 7), ("s5", 2), ("s1", 26)]},
    "rub": {"name": "Rub Case", "cost": 15, "cur": "rub", "pool": [("r5", 45), ("r15", 30), ("r30", 15), ("bear", 10)]},
    "ton": {"name": "TON Case", "cost": 10, "cur": "star", "pool": [("s5", 45), ("s10", 30), ("bear", 15), ("rose", 8), ("ring", 2)]},
    "gift": {"name": "Gift Box", "cost": 15, "cur": "star", "pool": [("s10", 40), ("bear", 25), ("heart", 20), ("rose", 12), ("cake", 3)]},
    "nft": {"name": "Luxury NFT", "cost": 50, "cur": "star", "pool": [("s15", 55), ("rose", 25), ("cake", 10), ("nft_lol", 6), ("nft_hat", 3), ("nft_watch", 1)]},
    "pepe": {"name": "Pepe Royal", "cost": 500, "cur": "star", "pool": [("ring", 45), ("nft_lol", 30), ("nft_hat", 15), ("nft_watch", 7), ("nft_cap", 2), ("nft_pepe", 1)]},
}

PVP_STATE = {"bets": [], "end_ts": 0, "spinning": False, "winner": None, "stop_deg": 0}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users_v2 (
                uid BIGINT PRIMARY KEY,
                name TEXT DEFAULT 'Player',
                stars DOUBLE PRECISION DEFAULT 0,
                rub DOUBLE PRECISION DEFAULT 0,
                inv JSONB DEFAULT '[]'::jsonb,
                ref_by BIGINT DEFAULT 0,
                refs INT DEFAULT 0,
                last_free BIGINT DEFAULT 0,
                done_tasks JSONB DEFAULT '[]'::jsonb,
                used_promos JSONB DEFAULT '[]'::jsonb
            );
            CREATE TABLE IF NOT EXISTS promos_v2 (
                code TEXT PRIMARY KEY,
                reward DOUBLE PRECISION DEFAULT 1,
                left_uses INT DEFAULT 10
            );
            CREATE TABLE IF NOT EXISTS tasks_v2 (
                id SERIAL PRIMARY KEY,
                channel TEXT UNIQUE,
                title TEXT,
                reward DOUBLE PRECISION DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS drops_v2 (
                id SERIAL PRIMARY KEY,
                uname TEXT,
                item_name TEXT,
                icon TEXT,
                ts BIGINT
            );
            CREATE TABLE IF NOT EXISTS ton_txs_v2 (
                hash TEXT PRIMARY KEY
            );
        """)
        await c.execute(
            "INSERT INTO tasks_v2 (channel, title, reward) VALUES ($1, $2, 1) ON CONFLICT (channel) DO NOTHING",
            REQ_CHANNEL, "Подписка на основной канал"
        )

def check_auth(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        recv_hash = parsed.pop("hash", "")
        data_check = chr(10).join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(calc_hash, recv_hash):
            return json.loads(parsed.get("user", "{}"))
    except Exception:
        pass
    return None

async def get_or_create_user(uid: int, name: str = "Player", ref_by: int = 0):
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users_v2 WHERE uid=$1", uid)
        if not row:
            await c.execute("INSERT INTO users_v2 (uid, name, ref_by) VALUES ($1, $2, $3)", uid, name, ref_by)
            if ref_by and ref_by != uid:
                await c.execute("UPDATE users_v2 SET stars = stars + 1, refs = refs + 1 WHERE uid=$1", ref_by)
            row = await c.fetchrow("SELECT * FROM users_v2 WHERE uid=$1", uid)
        return dict(row)

async def add_drop(uname: str, item_name: str, icon: str):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops_v2 (uname, item_name, icon, ts) VALUES ($1, $2, $3, $4)", uname, item_name, icon, now)
        await c.execute("DELETE FROM drops_v2 WHERE id NOT IN (SELECT id FROM drops_v2 ORDER BY id DESC LIMIT 10)")

# --- BOT COMMANDS ---
@dp.message(Command("start"))
async def cmd_start(m: Message):
    parts = (m.text or "").split()
    ref = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    await get_or_create_user(m.from_user.id, m.from_user.first_name or "Player", ref)
    try:
        if START_STICKER and not START_STICKER.endswith("example"):
            await m.answer_sticker(START_STICKER)
    except Exception:
        pass
    url = f"{RENDER_URL}/app" if RENDER_URL else "https://example.com"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=url))],
        [InlineKeyboardButton(text="📢 Наш канал", url="https://t.me/COHOCTbKANAL")]
    ])
    await m.answer(f"👋 Привет, <b>{m.from_user.first_name}</b>!\nОткрывай кейсы, играй в Коровку, Ракету и Апгрейд, забирай реальные подарки и NFT!", reply_markup=kb)

@dp.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Твой ID: <code>{m.from_user.id}</code>\n⚙️ ADMIN_ID: <code>{ADMIN_ID}</code>")

@dp.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет прав. Твой ID: <code>{m.from_user.id}</code>")
    parts = (m.text or "").split()
    if len(parts) < 4:
        return await m.answer("Формат: <code>/promo КОД ЗВЕЗДЫ АКТИВАЦИИ</code>\nПример: <code>/promo RUBUP 2 50</code>")
    code = parts[1].upper()
    try:
        rew = float(parts[2])
        uses = int(parts[3])
    except ValueError:
        return await m.answer("Ошибка в числах. Пример: <code>/promo RUBUP 2 50</code>")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO promos_v2 (code, reward, left_uses) VALUES ($1, $2, $3) ON CONFLICT (code) DO UPDATE SET reward=$2, left_uses=$3", code, rew, uses)
    await m.answer(f"✅ Промокод <b>{code}</b> на <b>{rew} ⭐</b> ({uses} акт.) создан!")

@dp.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) < 3:
        return await m.answer("Формат: <code>/give USER_ID СУММА</code>")
    uid, amt = int(parts[1]), float(parts[2])
    async with pool.acquire() as c:
        await c.execute("UPDATE users_v2 SET stars = stars + $1 WHERE uid=$2", amt, uid)
    await m.answer(f"✅ Выдано {amt} ⭐ пользователю {uid}")

@dp.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=2)
    if len(parts) < 3:
        return await m.answer("Формат: <code>/addtask @канал Название</code>")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks_v2 (channel, title, reward) VALUES ($1, $2, 1) ON CONFLICT (channel) DO UPDATE SET title=$2", parts[1], parts[2])
    await m.answer(f"✅ Задание {parts[1]} добавлено!")

@dp.message(F.sticker)
async def cmd_sticker_id(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID:\n<code>{m.sticker.file_id}</code>")

# --- PAYMENTS (STARS) ---
@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_payment(m: Message):
    payload = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup_"):
        amt = int(payload.split("_")[1])
        bonus = min(10, amt // 10)
        total = amt + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users_v2 SET stars = stars + $1 WHERE uid=$2", total, uid)
        await m.answer(f"✅ Пополнено <b>{amt} ⭐</b> + бонус <b>{bonus} ⭐</b> = <b>{total} ⭐</b>!")
    elif payload.startswith("nftfee_"):
        idx = int(payload.split("_")[1])
        async with pool.acquire() as c:
            row = await c.fetchrow("SELECT inv, name FROM users_v2 WHERE uid=$1", uid)
            inv = json.loads(row["inv"]) if isinstance(row["inv"], str) else list(row["inv"])
            if 0 <= idx < len(inv):
                item = inv.pop(idx)
                await c.execute("UPDATE users_v2 SET inv=$1::jsonb WHERE uid=$2", json.dumps(inv), uid)
                await m.answer(f"💎 Заявка на вывод <b>{item['name']}</b> оформлена! Напиши {OWNER_USER} для получения.")
                try:
                    await bot.send_message(ADMIN_ID, f"🚨 ВЫВОД NFT (комиссия 25 XTR оплачена):\nИгрок: {row['name']} (<code>{uid}</code>)\nПредмет: {item['icon']} {item['name']}")
                except Exception:
                    pass

# --- WEB API ---
async def api_state(req: web.Request):
    data = await req.json()
    u = check_auth(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False, "err": "auth"})
    user = await get_or_create_user(u["id"], u.get("first_name", "Player"))
    inv = json.loads(user["inv"]) if isinstance(user["inv"], str) else user["inv"]
    done = json.loads(user["done_tasks"]) if isinstance(user["done_tasks"], str) else user["done_tasks"]
    now = int(time.time())
    async with pool.acquire() as c:
        tasks = [dict(r) for r in await c.fetch("SELECT id, channel, title, reward FROM tasks_v2 ORDER BY id")]
        drops = [dict(r) for r in await c.fetch("SELECT uname, item_name, icon FROM drops_v2 WHERE ts > $1 ORDER BY id DESC LIMIT 10", now - 86400)]
    return web.json_response({
        "ok": True,
        "user": {
            "id": user["uid"], "name": user["name"], "stars": round(user["stars"], 2),
            "rub": round(user["rub"], 2), "inv": inv, "refs": user["refs"],
            "free_wait": max(0, 86400 - (now - user["last_free"])), "done_tasks": done
        },
        "tasks": tasks, "drops": drops, "wallet": TON_WALLET, "owner": OWNER_USER, "pvp": PVP_STATE
    })

async def api_open_case(req: web.Request):
    data = await req.json()
    u = check_auth(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    cid = data.get("case_id", "farm")
    case = CASES.get(cid)
    if not case:
        return web.json_response({"ok": False, "err": "bad case"})
    user = await get_or_create_user(u["id"], u.get("first_name", "Player"))
    now = int(time.time())
    if cid == "free":
        if now - user["last_free"] < 86400:
            return web.json_response({"ok": False, "err": "Таймер ещё не вышел"})
        try:
            mem = await bot.get_chat_member(REQ_CHANNEL, u["id"])
            if mem.status in ("left", "kicked"):
                return web.json_response({"ok": False, "err": f"Сначала подпишись на {REQ_CHANNEL}"})
        except Exception:
            pass
    else:
        bal = user["stars"] if case["cur"] == "star" else user["rub"]
        if bal < case["cost"]:
            return web.json_response({"ok": False, "err": "Недостаточно средств"})

    keys = [x[0] for x in case["pool"]]
    weights = [x[1] for x in case["pool"]]
    won_key = random.choices(keys, weights=weights, k=1)[0]
    won = ITEMS[won_key]

    inv = json.loads(user["inv"]) if isinstance(user["inv"], str) else list(user["inv"])
    stars, rub = user["stars"], user["rub"]
    if cid != "free":
        if case["cur"] == "star":
            stars -= case["cost"]
        else:
            rub -= case["cost"]

    if won["type"] == "star":
        stars += won["val"]
    elif won["type"] == "rub":
        rub += won["val"]
    else:
        inv.append({"key": won_key, "name": won["name"], "val": won["val"], "icon": won["icon"], "type": won["type"]})

    last_free = now if cid == "free" else user["last_free"]
    async with pool.acquire() as c:
        await c.execute("UPDATE users_v2 SET stars=$1, rub=$2, inv=$3::jsonb, last_free=$4 WHERE uid=$5", stars, rub, json.dumps(inv), last_free, u["id"])
    await add_drop(user["name"], won["name"], won["icon"])
    return web.json_response({"ok": True, "won": won, "stars": round(stars, 2), "rub": round(rub, 2), "inv": inv})

async def api_game(req: web.Request):
    data = await req.json()
    u = check_auth(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    user = await get_or_create_user(u["id"], u.get("first_name", "Player"))
    gtype = data.get("game")
    stars = user["stars"]
    inv = json.loads(user["inv"]) if isinstance(user["inv"], str) else list(user["inv"])

    if gtype == "cow":
        bet = float(data.get("bet", 1))
        diff = data.get("diff", "easy")
        step = int(data.get("step", 1))
        action = data.get("action", "step")
        mults = {"easy": [1.22, 1.48, 1.80, 2.20, 2.70], "med": [1.40, 1.95, 2.75, 3.90, 5.50], "hard": [1.85, 3.40, 6.30, 11.5, 21.0]}[diff]
        win_prob = {"easy": 0.72, "med": 0.62, "hard": 0.48}[diff]
        if action == "start":
            if bet < 1 or stars < bet:
                return web.json_response({"ok": False, "err": "Мало звёзд"})
            stars -= bet
            async with pool.acquire() as c:
                await c.execute("UPDATE users_v2 SET stars=$1 WHERE uid=$2", stars, u["id"])
            return web.json_response({"ok": True, "stars": round(stars, 2)})
        elif action == "step":
            alive = random.random() < win_prob
            m_val = mults[min(step - 1, len(mults) - 1)]
            return web.json_response({"ok": True, "alive": alive, "mult": m_val})
        elif action == "cashout":
            m_val = mults[min(step - 1, len(mults) - 1)]
            win_amt = round(bet * m_val, 2)
            stars += win_amt
            async with pool.acquire() as c:
                await c.execute("UPDATE users_v2 SET stars=$1 WHERE uid=$2", stars, u["id"])
            await add_drop(user["name"], f"Коровка {win_amt}⭐", "🐮")
            return web.json_response({"ok": True, "win": win_amt, "stars": round(stars, 2)})

    elif gtype == "rocket":
        bet = float(data.get("bet", 1))
        target = float(data.get("target", 2.0))
        if bet < 1 or stars < bet or target < 1.1:
            return web.json_response({"ok": False, "err": "Неверная ставка"})
        stars -= bet
        crash_point = round(max(1.0, (0.92 / random.random())), 2)
        won = crash_point >= target
        win_amt = round(bet * target, 2) if won else 0
        stars += win_amt
        async with pool.acquire() as c:
            await c.execute("UPDATE users_v2 SET stars=$1 WHERE uid=$2", stars, u["id"])
        if won:
            await add_drop(user["name"], f"Ракета x{target}", "🚀")
        return web.json_response({"ok": True, "crash": crash_point, "won": won, "win": win_amt, "stars": round(stars, 2)})

    elif gtype == "upgrade":
        bet_stars = float(data.get("bet_stars", 0))
        inv_idx = data.get("inv_idx", -1)
        target_key = data.get("target_key", "bear")
        target = ITEMS.get(target_key, ITEMS["bear"])
        if inv_idx >= 0 and inv_idx < len(inv):
            stake = inv[inv_idx]["val"]
        else:
            if bet_stars < 1 or stars < bet_stars:
                return web.json_response({"ok": False, "err": "Мало звёзд"})
            stake = bet_stars
        chance = min(80.0, max(1.0, round((stake / target["val"]) * 88.0, 1)))
        if inv_idx >= 0 and inv_idx < len(inv):
            inv.pop(inv_idx)
        else:
            stars -= bet_stars
        won = (random.random() * 100.0) < chance
        if won:
            if target["type"] == "star":
                stars += target["val"]
            else:
                inv.append({"key": target_key, "name": target["name"], "val": target["val"], "icon": target["icon"], "type": target["type"]})
            await add_drop(user["name"], f"Апгрейд {target['name']}", target["icon"])
        async with pool.acquire() as c:
            await c.execute("UPDATE users_v2 SET stars=$1, inv=$2::jsonb WHERE uid=$3", stars, json.dumps(inv), u["id"])
        return web.json_response({"ok": True, "won": won, "chance": chance, "stars": round(stars, 2), "inv": inv})

    elif gtype == "pvp":
        bet = float(data.get("bet", 2))
        if bet < 1 or stars < bet:
            return web.json_response({"ok": False, "err": "Мало звёзд"})
        stars -= bet
        async with pool.acquire() as c:
            await c.execute("UPDATE users_v2 SET stars=$1 WHERE uid=$2", stars, u["id"])
        PVP_STATE["bets"].append({"uid": u["id"], "name": user["name"], "bet": bet})
        if len(PVP_STATE["bets"]) >= 2 and not PVP_STATE["spinning"]:
            PVP_STATE["spinning"] = True
            total_pot = sum(b["bet"] for b in PVP_STATE["bets"])
            win_pot = round(total_pot * 0.9, 2)
            r = random.uniform(0, total_pot)
            acc, winner = 0, PVP_STATE["bets"][0]
            for b in PVP_STATE["bets"]:
                acc += b["bet"]
                if r <= acc:
                    winner = b
                    break
            async with pool.acquire() as c:
                await c.execute("UPDATE users_v2 SET stars = stars + $1 WHERE uid=$2", win_pot, winner["uid"])
            await add_drop(winner["name"], f"PvP {win_pot}⭐", "⚔️")
            PVP_STATE["winner"] = {"name": winner["name"], "win": win_pot}
            PVP_STATE["bets"] = []
            PVP_STATE["spinning"] = False
        return web.json_response({"ok": True, "stars": round(stars, 2), "pvp": PVP_STATE})

    return web.json_response({"ok": False})

async def api_action(req: web.Request):
    data = await req.json()
    u = check_auth(data.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    user = await get_or_create_user(u["id"], u.get("first_name", "Player"))
    act = data.get("act")
    stars, rub = user["stars"], user["rub"]
    inv = json.loads(user["inv"]) if isinstance(user["inv"], str) else list(user["inv"])

    if act == "exchange":
        direction = data.get("dir", "s2r")
        amt = float(data.get("amt", 0))
        if direction == "s2r" and amt >= 1 and stars >= amt:
            stars -= amt
            rub += round(amt * 1.5, 2)
        elif direction == "r2s" and amt >= 1.5 and rub >= amt:
            rub -= amt
            stars += round(amt / 1.5, 2)
        else:
            return web.json_response({"ok": False, "err": "Неверная сумма"})
        async with pool.acquire() as c:
            await c.execute("UPDATE users_v2 SET stars=$1, rub=$2 WHERE uid=$3", stars, rub, u["id"])
        return web.json_response({"ok": True, "stars": round(stars, 2), "rub": round(rub, 2)})

    elif act == "promo":
        code = str(data.get("code", "")).strip().upper()
        used = json.loads(user["used_promos"]) if isinstance(user["used_promos"], str) else list(user["used_promos"])
        if code in used:
            return web.json_response({"ok": False, "err": "Уже активирован"})
        async with pool.acquire() as c:
            pr = await c.fetchrow("SELECT * FROM promos_v2 WHERE code=$1", code)
            if not pr or pr["left_uses"] <= 0:
                return web.json_response({"ok": False, "err": "Промокод не найден или закончился"})
            stars += pr["reward"]
            used.append(code)
            await c.execute("UPDATE promos_v2 SET left_uses = left_uses - 1 WHERE code=$1", code)
            await c.execute("UPDATE users_v2 SET stars=$1, used_promos=$2::jsonb WHERE uid=$3", stars, json.dumps(used), u["id"])
        return web.json_response({"ok": True, "reward": pr["reward"], "stars": round(stars, 2)})

    elif act == "task":
        tid = int(data.get("tid", 0))
        done = json.loads(user["done_tasks"]) if isinstance(user["done_tasks"], str) else list(user["done_tasks"])
        if tid in done:
            return web.json_response({"ok": False, "err": "Уже выполнено"})
        async with pool.acquire() as c:
            t = await c.fetchrow("SELECT * FROM tasks_v2 WHERE id=$1", tid)
            if not t:
                return web.json_response({"ok": False})
            try:
                mem = await bot.get_chat_member(t["channel"], u["id"])
                if mem.status in ("left", "kicked"):
                    return web.json_response({"ok": False, "err": "Подписка не найдена"})
            except Exception:
                return web.json_response({"ok": False, "err": "Бот не админ в канале"})
            stars += t["reward"]
            done.append(tid)
            await c.execute("UPDATE users_v2 SET stars=$1, done_tasks=$2::jsonb WHERE uid=$3", stars, json.dumps(done), u["id"])
        return web.json_response({"ok": True, "stars": round(stars, 2), "done": done})

    elif act == "sell_item":
        idx = int(data.get("idx", -1))
        if 0 <= idx < len(inv):
            it = inv.pop(idx)
            stars += it["val"]
            async with pool.acquire() as c:
                await c.execute("UPDATE users_v2 SET stars=$1, inv=$2::jsonb WHERE uid=$3", stars, json.dumps(inv), u["id"])
            return web.json_response({"ok": True, "stars": round(stars, 2), "inv": inv})

    elif act == "withdraw_item":
        idx = int(data.get("idx", -1))
        if 0 <= idx < len(inv):
            it = inv[idx]
            if it["type"] == "nft":
                link = await bot.create_invoice_link(
                    title="Комиссия вывода NFT",
                    description=f"Вывод {it['name']}",
                    payload=f"nftfee_{idx}",
                    currency="XTR",
                    prices=[LabeledPrice(label="Комиссия 25 Stars", amount=25)]
                )
                return web.json_response({"ok": True, "invoice": link})
            inv.pop(idx)
            async with pool.acquire() as c:
                await c.execute("UPDATE users_v2 SET inv=$1::jsonb WHERE uid=$2", json.dumps(inv), u["id"])
            try:
                await bot.send_message(ADMIN_ID, f"🎁 ЗАЯВКА НА ВЫВОД ПОДАРКА:\nИгрок: {user['name']} (<code>{u['id']}</code>)\nПодарок: {it['icon']} {it['name']}")
            except Exception:
                pass
            return web.json_response({"ok": True, "inv": inv, "msg": f"Заявка создана! Напиши {OWNER_USER}"})

    elif act == "invoice":
        amt = max(1, int(data.get("amt", 10)))
        link = await bot.create_invoice_link(
            title=f"Пополнение {amt} Stars",
            description=f"+{min(10, amt // 10)} бонус Stars",
            payload=f"topup_{amt}",
            currency="XTR",
            prices=[LabeledPrice(label=f"{amt} Stars", amount=amt)]
        )
        return web.json_response({"ok": True, "invoice": link})

    return web.json_response({"ok": False})

async def serve_app(req: web.Request):
    return web.FileResponse("webapp/index.html")

async def webhook_handler(req: web.Request):
    if req.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        return web.Response(status=403)
    data = await req.json()
    await dp.feed_webhook_update(bot, data)
    return web.Response(text="ok")

async def on_startup(app: web.Application):
    await init_db()
    if RENDER_URL:
        await bot.set_webhook(f"{RENDER_URL}/webhook", secret_token=WEBHOOK_SECRET, drop_pending_updates=True)
        logging.info(f"Webhook set: {RENDER_URL}/webhook")

def main():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.router.add_get("/app", serve_app)
    app.router.add_post("/webhook", webhook_handler)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/case", api_open_case)
    app.router.add_post("/api/game", api_game)
    app.router.add_post("/api/action", api_action)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))

if __name__ == "__main__":
    main()
