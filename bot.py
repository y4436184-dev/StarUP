import asyncio, hashlib, hmac, json, logging, os, random, time, urllib.parse
import aiohttp, asyncpg
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Message, PreCheckoutQuery, WebAppInfo

logging.basicConfig(level=logging.INFO)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "starup_sec")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
ADMIN_USER = "cohoctb"
REQ_CH = "@COHOCTbKANAL"
TON_ADDR = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_RATE = 50
RUB_RATE = 1.5
START_STICKER = os.getenv("START_STICKER", "CAACAgIAAxkBAAEMY5Fm8v3p6b_h_2s_3p6b_h_2s_3p6b_hAAI")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)
pool: asyncpg.Pool = None
pvp_pot = {"players": [], "end_at": 0, "round": 1}

GIFTS = {
    "bear": {"name": "Мишка", "emoji": "🧸", "val": 15, "nft": False},
    "heart": {"name": "Сердце", "emoji": "💝", "val": 15, "nft": False},
    "rose": {"name": "Роза", "emoji": "🌹", "val": 25, "nft": False},
    "cake": {"name": "Торт", "emoji": "🎂", "val": 50, "nft": False},
    "rocket": {"name": "Ракета", "emoji": "🚀", "val": 50, "nft": False},
    "trophy": {"name": "Кубок", "emoji": "🏆", "val": 100, "nft": False},
    "ring": {"name": "Кольцо", "emoji": "💍", "val": 100, "nft": False},
    "diamond": {"name": "Бриллиант", "emoji": "💎", "val": 100, "nft": False},
    "lolpop": {"name": "Lol Pop NFT", "emoji": "🍭", "val": 150, "nft": True},
    "calendar": {"name": "Desk Calendar NFT", "emoji": "📅", "val": 180, "nft": True},
    "candle": {"name": "B-Day Candle NFT", "emoji": "🕯️", "val": 200, "nft": True},
    "tophat": {"name": "Top Hat NFT", "emoji": "🎩", "val": 350, "nft": True},
    "watch": {"name": "Swiss Watch NFT", "emoji": "⌚", "val": 550, "nft": True},
    "signet": {"name": "Signet Ring NFT", "emoji": "💍", "val": 750, "nft": True},
    "cigar": {"name": "Vintage Cigar NFT", "emoji": "🍾", "val": 1100, "nft": True},
    "cap": {"name": "Durov's Cap NFT", "emoji": "🧢", "val": 2500, "nft": True},
    "pepe": {"name": "Plush Pepe NFT", "emoji": "🐸", "val": 8500, "nft": True},
}

CASES = {
    "free": {"cost": 0, "cur": "stars", "items": [
        {"t": "stars", "v": 1, "n": "1 ⭐", "e": "⭐", "w": 55},
        {"t": "stars", "v": 2, "n": "2 ⭐", "e": "⭐", "w": 25},
        {"t": "stars", "v": 3, "n": "3 ⭐", "e": "🌟", "w": 12},
        {"t": "stars", "v": 4, "n": "4 ⭐", "e": "🌟", "w": 5},
        {"t": "stars", "v": 5, "n": "5 ⭐", "e": "💫", "w": 2.5},
        {"t": "gift", "g": "bear", "n": "Мишка", "e": "🧸", "w": 0.5},
    ]},
    "farm": {"cost": 1, "cur": "stars", "items": [
        {"t": "stars", "v": 0, "n": "0 ⭐", "e": "💨", "w": 34},
        {"t": "stars", "v": 1, "n": "1 ⭐", "e": "⭐", "w": 38},
        {"t": "stars", "v": 2, "n": "2 ⭐", "e": "🌟", "w": 20},
        {"t": "stars", "v": 3, "n": "3 ⭐", "e": "💫", "w": 6.5},
        {"t": "stars", "v": 5, "n": "5 ⭐", "e": "🔥", "w": 1.5},
    ]},
    "rub": {"cost": 15, "cur": "rub", "items": [
        {"t": "rub", "v": 5, "n": "5 ₽", "e": "🪙", "w": 45},
        {"t": "rub", "v": 15, "n": "15 ₽", "e": "💵", "w": 33},
        {"t": "rub", "v": 30, "n": "30 ₽", "e": "💸", "w": 15},
        {"t": "rub", "v": 75, "n": "75 ₽", "e": "💰", "w": 5},
        {"t": "gift", "g": "bear", "n": "Мишка", "e": "🧸", "w": 2},
    ]},
    "ton": {"cost": 10, "cur": "stars", "items": [
        {"t": "stars", "v": 4, "n": "4 ⭐", "e": "⭐", "w": 44},
        {"t": "stars", "v": 10, "n": "10 ⭐", "e": "💠", "w": 30},
        {"t": "gift", "g": "bear", "n": "Мишка", "e": "🧸", "w": 16},
        {"t": "gift", "g": "rose", "n": "Роза", "e": "🌹", "w": 7.5},
        {"t": "gift", "g": "rocket", "n": "Ракета", "e": "🚀", "w": 2},
        {"t": "gift", "g": "diamond", "n": "Бриллиант", "e": "💎", "w": 0.5},
    ]},
    "gift": {"cost": 15, "cur": "stars", "items": [
        {"t": "stars", "v": 6, "n": "6 ⭐", "e": "⭐", "w": 45},
        {"t": "gift", "g": "bear", "n": "Мишка", "e": "🧸", "w": 25},
        {"t": "gift", "g": "heart", "n": "Сердце", "e": "💝", "w": 18},
        {"t": "gift", "g": "rose", "n": "Роза", "e": "🌹", "w": 10},
        {"t": "gift", "g": "cake", "n": "Торт", "e": "🎂", "w": 2},
    ]},
    "nft": {"cost": 50, "cur": "stars", "items": [
        {"t": "stars", "v": 15, "n": "15 ⭐", "e": "⭐", "w": 55},
        {"t": "stars", "v": 25, "n": "25 ⭐", "e": "🌟", "w": 35},
        {"t": "gift", "g": "lolpop", "n": "Lol Pop NFT", "e": "🍭", "w": 5.5},
        {"t": "gift", "g": "calendar", "n": "Desk Calendar NFT", "e": "📅", "w": 3},
        {"t": "gift", "g": "candle", "n": "B-Day Candle NFT", "e": "🕯️", "w": 1.5},
    ]},
    "durov": {"cost": 150, "cur": "stars", "items": [
        {"t": "stars", "v": 45, "n": "45 ⭐", "e": "⭐", "w": 52},
        {"t": "gift", "g": "trophy", "n": "Кубок", "e": "🏆", "w": 36},
        {"t": "gift", "g": "tophat", "n": "Top Hat NFT", "e": "🎩", "w": 8},
        {"t": "gift", "g": "watch", "n": "Swiss Watch NFT", "e": "⌚", "w": 3},
        {"t": "gift", "g": "cap", "n": "Durov's Cap NFT", "e": "🧢", "w": 1},
    ]},
    "pepe": {"cost": 500, "cur": "stars", "items": [
        {"t": "stars", "v": 150, "n": "150 ⭐", "e": "⭐", "w": 55},
        {"t": "gift", "g": "tophat", "n": "Top Hat NFT", "e": "🎩", "w": 28},
        {"t": "gift", "g": "signet", "n": "Signet Ring NFT", "e": "💍", "w": 11},
        {"t": "gift", "g": "cigar", "n": "Vintage Cigar NFT", "e": "🍾", "w": 5},
        {"t": "gift", "g": "pepe", "n": "Plush Pepe NFT", "e": "🐸", "w": 1},
    ]},
}

ADVENT = [
    {"d": 1, "t": "stars", "v": 1, "n": "1 ⭐"},
    {"d": 2, "t": "rub", "v": 3, "n": "3 ₽"},
    {"d": 3, "t": "stars", "v": 2, "n": "2 ⭐"},
    {"d": 4, "t": "rub", "v": 5, "n": "5 ₽"},
    {"d": 5, "t": "stars", "v": 3, "n": "3 ⭐"},
    {"d": 6, "t": "rub", "v": 8, "n": "8 ₽"},
    {"d": 7, "t": "stars", "v": 5, "n": "5 ⭐"},
    {"d": 8, "t": "rub", "v": 10, "n": "10 ₽"},
    {"d": 9, "t": "stars", "v": 4, "n": "4 ⭐"},
    {"d": 10, "t": "rub", "v": 15, "n": "15 ₽"},
    {"d": 11, "t": "stars", "v": 6, "n": "6 ⭐"},
    {"d": 12, "t": "rub", "v": 20, "n": "20 ₽"},
    {"d": 13, "t": "stars", "v": 8, "n": "8 ⭐"},
    {"d": 14, "t": "gift", "g": "bear", "n": "🧸 Мишка"},
]

COW_MODES = {
    "easy": {"safe": 0.72, "mults": [1.22, 1.55, 2.0, 2.6, 3.4, 4.5, 6.0]},
    "med": {"safe": 0.62, "mults": [1.4, 2.05, 3.1, 4.7, 7.2, 11.0, 17.0]},
    "hard": {"safe": 0.48, "mults": [1.85, 3.5, 6.8, 13.0, 25.0, 48.0, 95.0]},
}

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as c:
        await c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                uid BIGINT PRIMARY KEY, name TEXT, username TEXT,
                avail DOUBLE PRECISION DEFAULT 0, rub DOUBLE PRECISION DEFAULT 0,
                ref_by BIGINT, refs INT DEFAULT 0, last_free BIGINT DEFAULT 0,
                adv_day INT DEFAULT 0, adv_last BIGINT DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS tasks (id SERIAL PRIMARY KEY, title TEXT, url TEXT, chat TEXT, reward INT DEFAULT 1);
            CREATE TABLE IF NOT EXISTS user_tasks (uid BIGINT, tid INT, PRIMARY KEY(uid, tid));
            CREATE TABLE IF NOT EXISTS drops (id SERIAL PRIMARY KEY, uname TEXT, item TEXT, emoji TEXT, ts BIGINT);
            CREATE TABLE IF NOT EXISTS promos (code TEXT PRIMARY KEY, reward INT, left_uses INT);
            CREATE TABLE IF NOT EXISTS promo_uses (uid BIGINT, code TEXT, PRIMARY KEY(uid, code));
            CREATE TABLE IF NOT EXISTS inv (id SERIAL PRIMARY KEY, uid BIGINT, gkey TEXT, status TEXT DEFAULT 'hold');
            CREATE TABLE IF NOT EXISTS ton_tx (lt TEXT PRIMARY KEY);
        """)
        for col, typ in [("rub", "DOUBLE PRECISION DEFAULT 0"), ("adv_day", "INT DEFAULT 0"), ("adv_last", "BIGINT DEFAULT 0")]:
            await c.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col} {typ}")
        if await c.fetchval("SELECT COUNT(*) FROM tasks") == 0:
            await c.execute("INSERT INTO tasks(title,url,chat,reward) VALUES($1,$2,$3,1)", "Подписка на @COHOCTbKANAL", "https://t.me/COHOCTbKANAL", REQ_CH)

async def log_drop(uname: str, item: str, emoji: str):
    now = int(time.time())
    async with pool.acquire() as c:
        await c.execute("INSERT INTO drops(uname,item,emoji,ts) VALUES($1,$2,$3,$4)", uname[:14], item, emoji, now)
        await c.execute("DELETE FROM drops WHERE ts < $1 OR id NOT IN (SELECT id FROM drops ORDER BY id DESC LIMIT 10)", now - 86400)

async def is_sub(uid: int, chat: str) -> bool:
    try:
        m = await bot.get_chat_member(chat, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False

def verify_init(init_data: str) -> dict | None:
    try:
        p = dict(urllib.parse.parse_qsl(init_data, strict_parsing=True))
        h = p.pop("hash", "")
        dcs = chr(10).join(f"{k}={v}" for k, v in sorted(p.items()))
        sk = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        if hmac.compare_digest(hmac.new(sk, dcs.encode(), hashlib.sha256).hexdigest(), h):
            return json.loads(p.get("user", "{}"))
    except Exception:
        pass
    return None

@router.message(CommandStart())
async def cmd_start(m: Message):
    args = m.text.split()
    ref = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    uid = m.from_user.id
    async with pool.acquire() as c:
        u = await c.fetchrow("SELECT uid FROM users WHERE uid=$1", uid)
        if not u:
            bonus = 1 if (ref and ref != uid) else 0
            await c.execute("INSERT INTO users(uid,name,username,avail,ref_by) VALUES($1,$2,$3,$4,$5)",
                            uid, m.from_user.first_name or "Player", m.from_user.username or "", bonus, ref if ref != uid else None)
            if ref and ref != uid:
                await c.execute("UPDATE users SET avail=avail+2, refs=refs+1 WHERE uid=$1", ref)
                try:
                    await bot.send_message(ref, f"🎉 Новый реферал <b>{m.from_user.first_name}</b>! Тебе начислено <b>+2 ⭐</b>")
                except Exception:
                    pass
    try:
        if START_STICKER:
            await m.answer_sticker(START_STICKER)
    except Exception:
        pass
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚀 Открыть StarUp", web_app=WebAppInfo(url=f"{BASE_URL}/app"))]])
    await m.answer(f"👋 Привет, <b>{m.from_user.first_name}</b>!\n\nКрути кейсы, играй в Коровку, Ракету, Апгрейд и PvP Арену.\nЗа выводом призов пиши @{ADMIN_USER}", reply_markup=kb)

@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Твой ID: <code>{m.from_user.id}</code>\n⚙️ ADMIN_ID в настройках: <code>{ADMIN_ID}</code>")

@router.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет прав. Твой ID: <code>{m.from_user.id}</code>")
    p = m.text.split()
    if len(p) != 4 or not p[2].isdigit() or not p[3].isdigit():
        return await m.answer("Формат: <code>/promo КОД ЗВЁЗДЫ АКТИВАЦИИ</code>\nПример: <code>/promo RUBUP 2 50</code>")
    code, rew, uses = p[1].upper(), int(p[2]), int(p[3])
    async with pool.acquire() as c:
        await c.execute("INSERT INTO promos(code,reward,left_uses) VALUES($1,$2,$3) ON CONFLICT(code) DO UPDATE SET reward=$2, left_uses=$3", code, rew, uses)
    await m.answer(f"🎟 Промокод <b>{code}</b> на <b>+{rew} ⭐</b> ({uses} активаций) успешно создан!")

@router.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    p = m.text.split()
    if len(p) == 3 and p[1].isdigit():
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", float(p[2]), int(p[1]))
        await m.answer(f"✅ Начислено {p[2]} ⭐ пользователю <code>{p[1]}</code>")

@router.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    p = m.text.split(maxsplit=3)
    if len(p) < 4:
        return await m.answer("Формат: <code>/addtask @username ссылка Название</code>")
    async with pool.acquire() as c:
        await c.execute("INSERT INTO tasks(title,url,chat,reward) VALUES($1,$2,$3,1)", p[3], p[2], p[1])
    await m.answer(f"✅ Задание «{p[3]}» (+1 ⭐) добавлено!")

@router.message(F.sticker)
async def on_sticker(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"Sticker ID:\n<code>{m.sticker.file_id}</code>")

@router.pre_checkout_query()
async def pre_chk(q: PreCheckoutQuery):
    await q.answer(ok=True)

@router.message(F.successful_payment)
async def on_pay(m: Message):
    pl = m.successful_payment.invoice_payload
    uid = m.from_user.id
    if pl.startswith("topup_"):
        amt = int(pl.split("_")[1])
        bonus = min(10, amt // 10) if amt >= 10 else 0
        total = amt + bonus
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", total, uid)
        b_txt = f" (+{bonus} ⭐ бонус)" if bonus else ""
        await m.answer(f"✅ Баланс пополнен на <b>+{total} ⭐</b>{b_txt}!")
    elif pl.startswith("nftfee_"):
        inv_id = int(pl.split("_")[1])
        async with pool.acquire() as c:
            row = await c.fetchrow("UPDATE inv SET status='withdraw' WHERE id=$1 AND uid=$2 AND status='hold' RETURNING gkey", inv_id, uid)
        if row:
            g = GIFTS[row["gkey"]]
            await m.answer(f"✅ Комиссия 25 ⭐ оплачена! Заявка на вывод <b>{g['emoji']} {g['name']}</b> создана.\nНапиши @{ADMIN_USER} для получения.")
            try:
                await bot.send_message(ADMIN_ID, f"💎 <b>ВЫВОД NFT (оплачено 25⭐)</b>\nИгрок: @{m.from_user.username or uid} (<code>{uid}</code>)\nПодарок: {g['emoji']} {g['name']}")
            except Exception:
                pass

async def settle_pvp():
    while True:
        await asyncio.sleep(1)
        if pvp_pot["players"] and pvp_pot["end_at"] > 0 and time.time() >= pvp_pot["end_at"]:
            pls = pvp_pot["players"]
            tot = sum(p["bet"] for p in pls)
            r = random.uniform(0, tot)
            acc = 0
            win = pls[0]
            for p in pls:
                acc += p["bet"]
                if r <= acc:
                    win = p
                    break
            prize = round(tot * 0.9, 2) if len(pls) > 1 else tot
            async with pool.acquire() as c:
                await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", prize, win["uid"])
            if len(pls) > 1:
                await log_drop(win["name"], f"Арена {prize}⭐", "⚔️")
            pvp_pot["players"] = []
            pvp_pot["end_at"] = 0
            pvp_pot["round"] += 1

async def ton_watcher():
    while True:
        await asyncio.sleep(20)
        if not pool:
            continue
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(f"https://toncenter.com/api/v2/getTransactions?address={TON_ADDR}&limit=10") as r:
                    data = await r.json()
            for tx in data.get("result", []):
                lt = str(tx.get("transaction_id", {}).get("lt", ""))
                in_m = tx.get("in_msg", {})
                val = int(in_m.get("value", 0))
                msg = str(in_m.get("message", "")).strip()
                if val > 0 and msg.startswith("star") and msg[4:].isdigit():
                    async with pool.acquire() as c:
                        if not await c.fetchval("SELECT lt FROM ton_tx WHERE lt=$1", lt):
                            await c.execute("INSERT INTO ton_tx(lt) VALUES($1)", lt)
                            stars = round((val / 1e9) * TON_RATE, 2)
                            uid = int(msg[4:])
                            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", stars, uid)
                            try:
                                await bot.send_message(uid, f"💎 Получен перевод TON! Зачислено <b>+{stars} ⭐</b>")
                            except Exception:
                                pass
        except Exception:
            pass

async def api_state(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False}, status=403)
    uid = u["id"]
    now = int(time.time())
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE uid=$1", uid)
        if not row:
            await c.execute("INSERT INTO users(uid,name,username) VALUES($1,$2,$3)", uid, u.get("first_name", "Player"), u.get("username", ""))
            row = await c.fetchrow("SELECT * FROM users WHERE uid=$1", uid)
        tasks = [dict(r) for r in await c.fetch("SELECT t.id,t.title,t.url,t.reward,(ut.uid IS NOT NULL) AS done FROM tasks t LEFT JOIN user_tasks ut ON t.id=ut.tid AND ut.uid=$1", uid)]
        inv = [dict(r) for r in await c.fetch("SELECT id,gkey FROM inv WHERE uid=$1 AND status='hold' ORDER BY id DESC", uid)]
        drops = [dict(r) for r in await c.fetch("SELECT uname,item,emoji FROM drops WHERE ts>$1 ORDER BY id DESC LIMIT 10", now - 86400)]
    for it in inv:
        it.update(GIFTS.get(it["gkey"], {}))
    free_cd = max(0, 86400 - (now - row["last_free"]))
    adv_ready = (now - row["adv_last"]) >= 86400 and row["adv_day"] < len(ADVENT)
    return web.json_response({
        "ok": True, "uid": uid, "avail": round(row["avail"], 2), "rub": round(row["rub"], 2),
        "refs": row["refs"], "free_cd": free_cd, "tasks": tasks, "inv": inv, "drops": drops,
        "cases": CASES, "gifts": GIFTS, "ton_addr": TON_ADDR, "ton_rate": TON_RATE, "rub_rate": RUB_RATE,
        "admin_user": ADMIN_USER, "bot_user": (await bot.get_me()).username,
        "advent": ADVENT, "adv_day": row["adv_day"], "adv_ready": adv_ready,
        "pvp": {"players": pvp_pot["players"], "left": max(0, int(pvp_pot["end_at"] - time.time())) if pvp_pot["end_at"] else 0}
    })

async def api_open_case(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, cid = u["id"], d.get("cid", "farm")
    cs = CASES.get(cid)
    if not cs:
        return web.json_response({"ok": False, "err": "Нет кейса"})
    now = int(time.time())
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE uid=$1", uid)
        if cid == "free":
            if now - row["last_free"] < 86400:
                return web.json_response({"ok": False, "err": "Ещё не прошло 24 часа"})
            if not await is_sub(uid, REQ_CH):
                return web.json_response({"ok": False, "err": f"Подпишись на {REQ_CH}"})
            await c.execute("UPDATE users SET last_free=$1 WHERE uid=$2", now, uid)
        else:
            col = "rub" if cs["cur"] == "rub" else "avail"
            if row[col] < cs["cost"]:
                return web.json_response({"ok": False, "err": "Недостаточно средств"})
            await c.execute(f"UPDATE users SET {col}={col}-$1 WHERE uid=$2", cs["cost"], uid)
        items = cs["items"]
        win = random.choices(items, weights=[x["w"] for x in items])[0]
        if win["t"] == "stars" and win["v"] > 0:
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", win["v"], uid)
        elif win["t"] == "rub" and win["v"] > 0:
            await c.execute("UPDATE users SET rub=rub+$1 WHERE uid=$2", win["v"], uid)
        elif win["t"] == "gift":
            await c.execute("INSERT INTO inv(uid,gkey) VALUES($1,$2)", uid, win["g"])
    if win.get("v", 1) > 0:
        await log_drop(u.get("first_name", "Player"), win["n"], win["e"])
    return web.json_response({"ok": True, "win": win})

async def api_cow(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, mode = u["id"], d.get("mode", "easy")
    bet, step = float(d.get("bet", 1)), int(d.get("step", 1))
    cfg = COW_MODES.get(mode, COW_MODES["easy"])
    if bet < 1 or step < 1 or step > len(cfg["mults"]):
        return web.json_response({"ok": False, "err": "Неверная ставка"})
    if step == 1:
        async with pool.acquire() as c:
            if await c.fetchval("SELECT avail FROM users WHERE uid=$1", uid) < bet:
                return web.json_response({"ok": False, "err": "Мало звёзд"})
            await c.execute("UPDATE users SET avail=avail-$1 WHERE uid=$2", bet, uid)
    alive = random.random() < cfg["safe"]
    mult = cfg["mults"][step - 1]
    return web.json_response({"ok": True, "alive": alive, "mult": mult, "win": round(bet * mult, 2)})

async def api_cow_claim(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    win = round(float(d.get("win", 0)), 2)
    if win > 0:
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", win, u["id"])
        await log_drop(u.get("first_name", "Player"), f"Коровка {win}⭐", "🐮")
    return web.json_response({"ok": True})

async def api_rocket_start(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    bet = float(d.get("bet", 1))
    if bet < 1:
        return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
    async with pool.acquire() as c:
        if await c.fetchval("SELECT avail FROM users WHERE uid=$1", u["id"]) < bet:
            return web.json_response({"ok": False, "err": "Мало звёзд"})
        await c.execute("UPDATE users SET avail=avail-$1 WHERE uid=$2", bet, u["id"])
    r = random.random()
    crash = 1.0 if r < 0.08 else round(min(25.0, 0.92 / (1.0 - r)), 2)
    return web.json_response({"ok": True, "crash": max(1.01, crash)})

async def api_rocket_claim(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    win = round(float(d.get("win", 0)), 2)
    if win > 0:
        async with pool.acquire() as c:
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", win, u["id"])
        await log_drop(u.get("first_name", "Player"), f"Ракета {win}⭐", "🚀")
    return web.json_response({"ok": True})

async def api_upgrade(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    inv_id = d.get("inv_id")
    bet = float(d.get("bet", 0))
    t_gift = d.get("target_gift")
    t_mult = float(d.get("target_mult", 2))
    async with pool.acquire() as c:
        if inv_id:
            row = await c.fetchrow("DELETE FROM inv WHERE id=$1 AND uid=$2 AND status='hold' RETURNING gkey", int(inv_id), uid)
            if not row:
                return web.json_response({"ok": False, "err": "Предмет не найден"})
            bet = GIFTS[row["gkey"]]["val"]
        else:
            if bet < 1 or await c.fetchval("SELECT avail FROM users WHERE uid=$1", uid) < bet:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            await c.execute("UPDATE users SET avail=avail-$1 WHERE uid=$2", bet, uid)
        target_val = GIFTS[t_gift]["val"] if t_gift else round(bet * t_mult, 2)
        if target_val <= bet:
            return web.json_response({"ok": False, "err": "Цель должна быть дороже ставки"})
        chance = min(82.0, max(1.0, round((bet / target_val) * 88.0, 2)))
        roll = round(random.uniform(0, 100), 2)
        won = roll <= chance
        if won:
            if t_gift:
                await c.execute("INSERT INTO inv(uid,gkey) VALUES($1,$2)", uid, t_gift)
                g = GIFTS[t_gift]
                await log_drop(u.get("first_name", "Player"), g["name"], g["emoji"])
            else:
                await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", target_val, uid)
                await log_drop(u.get("first_name", "Player"), f"Апгрейд {target_val}⭐", "⚡")
    return web.json_response({"ok": True, "won": won, "chance": chance, "roll": roll})

async def api_pvp_join(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    bet = float(d.get("bet", 2))
    if bet < 1:
        return web.json_response({"ok": False, "err": "Мин. ставка 1 ⭐"})
    async with pool.acquire() as c:
        if await c.fetchval("SELECT avail FROM users WHERE uid=$1", u["id"]) < bet:
            return web.json_response({"ok": False, "err": "Мало звёзд"})
        await c.execute("UPDATE users SET avail=avail-$1 WHERE uid=$2", bet, u["id"])
    pvp_pot["players"].append({"uid": u["id"], "name": u.get("first_name", "Player")[:10], "bet": bet})
    if len({p["uid"] for p in pvp_pot["players"]}) >= 2 and pvp_pot["end_at"] == 0:
        pvp_pot["end_at"] = time.time() + 20
    return web.json_response({"ok": True})

async def api_inv_action(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, inv_id, act = u["id"], int(d.get("inv_id", 0)), d.get("act")
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT gkey FROM inv WHERE id=$1 AND uid=$2 AND status='hold'", inv_id, uid)
        if not row:
            return web.json_response({"ok": False, "err": "Предмет не найден"})
        g = GIFTS[row["gkey"]]
        if act == "sell":
            await c.execute("DELETE FROM inv WHERE id=$1", inv_id)
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", g["val"], uid)
            return web.json_response({"ok": True, "msg": f"Продано за +{g['val']} ⭐"})
        if act == "withdraw":
            if g["nft"]:
                link = await bot.create_invoice_link(title=f"Комиссия вывода {g['name']}", description="Оплата комиссии 25 Stars за вывод NFT", payload=f"nftfee_{inv_id}", currency="XTR", prices=[LabeledPrice(label="Комиссия NFT", amount=25)])
                return web.json_response({"ok": True, "invoice": link})
            await c.execute("UPDATE inv SET status='withdraw' WHERE id=$1", inv_id)
            try:
                await bot.send_message(ADMIN_ID, f"🎁 <b>ЗАЯВКА НА ВЫВОД</b>\nИгрок: @{u.get('username') or uid} (<code>{uid}</code>)\nПриз: {g['emoji']} {g['name']}")
            except Exception:
                pass
            return web.json_response({"ok": True, "withdraw_done": True})
    return web.json_response({"ok": False})

async def api_exchange(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, direction, amt = u["id"], d.get("dir", "s2r"), float(d.get("amt", 0))
    if amt < 1:
        return web.json_response({"ok": False, "err": "Минимум 1"})
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT avail,rub FROM users WHERE uid=$1", uid)
        if direction == "s2r":
            if row["avail"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно звёзд"})
            got = round(amt * RUB_RATE, 2)
            await c.execute("UPDATE users SET avail=avail-$1, rub=rub+$2 WHERE uid=$3", amt, got, uid)
        else:
            if row["rub"] < amt:
                return web.json_response({"ok": False, "err": "Недостаточно рублей"})
            got = round(amt / RUB_RATE, 2)
            await c.execute("UPDATE users SET rub=rub-$1, avail=avail+$2 WHERE uid=$3", amt, got, uid)
    return web.json_response({"ok": True})

async def api_advent(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid = u["id"]
    now = int(time.time())
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT adv_day, adv_last FROM users WHERE uid=$1", uid)
        if now - row["adv_last"] < 86400 or row["adv_day"] >= len(ADVENT):
            return web.json_response({"ok": False, "err": "Сегодня награда уже получена"})
        item = ADVENT[row["adv_day"]]
        await c.execute("UPDATE users SET adv_day=adv_day+1, adv_last=$1 WHERE uid=$2", now, uid)
        if item["t"] == "stars":
            await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", item["v"], uid)
        elif item["t"] == "rub":
            await c.execute("UPDATE users SET rub=rub+$1 WHERE uid=$2", item["v"], uid)
        elif item["t"] == "gift":
            await c.execute("INSERT INTO inv(uid,gkey) VALUES($1,$2)", uid, item["g"])
    return web.json_response({"ok": True, "item": item})

async def api_promo(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, code = u["id"], d.get("code", "").strip().upper()
    async with pool.acquire() as c:
        p = await c.fetchrow("SELECT * FROM promos WHERE code=$1 AND left_uses>0", code)
        if not p:
            return web.json_response({"ok": False, "err": "Промокод не найден или закончился"})
        if await c.fetchval("SELECT 1 FROM promo_uses WHERE uid=$1 AND code=$2", uid, code):
            return web.json_response({"ok": False, "err": "Ты уже активировал этот код"})
        await c.execute("INSERT INTO promo_uses(uid,code) VALUES($1,$2)", uid, code)
        await c.execute("UPDATE promos SET left_uses=left_uses-1 WHERE code=$1", code)
        await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", p["reward"], uid)
    return web.json_response({"ok": True, "reward": p["reward"]})

async def api_task(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    uid, tid = u["id"], int(d.get("tid", 0))
    async with pool.acquire() as c:
        t = await c.fetchrow("SELECT * FROM tasks WHERE id=$1", tid)
        if not t or await c.fetchval("SELECT 1 FROM user_tasks WHERE uid=$1 AND tid=$2", uid, tid):
            return web.json_response({"ok": False, "err": "Уже выполнено"})
        if t["chat"] and not await is_sub(uid, t["chat"]):
            return web.json_response({"ok": False, "err": "Сначала подпишись на канал!"})
        await c.execute("INSERT INTO user_tasks(uid,tid) VALUES($1,$2)", uid, tid)
        await c.execute("UPDATE users SET avail=avail+$1 WHERE uid=$2", t["reward"], uid)
    return web.json_response({"ok": True, "reward": t["reward"]})

async def api_invoice(req):
    d = await req.json()
    u = verify_init(d.get("initData", ""))
    if not u:
        return web.json_response({"ok": False})
    amt = max(1, min(10000, int(d.get("amt", 10))))
    bonus = min(10, amt // 10) if amt >= 10 else 0
    link = await bot.create_invoice_link(title=f"Пополнение {amt} ⭐", description=f"Зачисление {amt + bonus} ⭐ на баланс StarUp", payload=f"topup_{amt}", currency="XTR", prices=[LabeledPrice(label="Telegram Stars", amount=amt)])
    return web.json_response({"ok": True, "link": link})

async def serve_app(req):
    return web.FileResponse("webapp/index.html")

async def on_start(app):
    await init_db()
    if BASE_URL:
        await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=WEBHOOK_SECRET)
    asyncio.create_task(settle_pvp())
    asyncio.create_task(ton_watcher())

def main():
    app = web.Application()
    app.on_startup.append(on_start)
    app.router.add_get("/app", serve_app)
    app.router.add_post("/webhook", lambda r: dp.feed_webhook_update(bot, await r.json()) or web.Response(text="ok"))
    for path, fn in [
        ("/api/state", api_state), ("/api/open_case", api_open_case), ("/api/cow", api_cow),
        ("/api/cow_claim", api_cow_claim), ("/api/rocket_start", api_rocket_start), ("/api/rocket_claim", api_rocket_claim),
        ("/api/upgrade", api_upgrade), ("/api/pvp_join", api_pvp_join), ("/api/inv_action", api_inv_action),
        ("/api/exchange", api_exchange), ("/api/advent", api_advent), ("/api/promo", api_promo),
        ("/api/task", api_task), ("/api/invoice", api_invoice)
    ]:
        app.router.add_post(path, fn)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", 8080)))

if __name__ == "__main__":
    main()
