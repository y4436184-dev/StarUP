import asyncio, hashlib, hmac, json, logging, os, random, time
from urllib.parse import parse_qsl
import aiohttp, asyncpg
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Message, PreCheckoutQuery, WebAppInfo
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

TOKEN = os.environ["BOT_TOKEN"]
DB_URL = os.environ["DATABASE_URL"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
SECRET = os.environ["WEBHOOK_SECRET"]

SUPPORT = "cohoctb"
CHANNEL = "@COHOCTbKANAL"
STICKER = os.getenv("START_STICKER", "")
WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_RATE, RUB_RATE, REWARD, REF_BONUS, ARENA_WAIT, NFT_FEE = 50, 1.5, 1, 2, 25, 25

COW_CFG = {
    "easy": {"risk": 0.15, "mults": [1.12, 1.28, 1.48, 1.72, 2.0, 2.32, 2.65]},
    "normal": {"risk": 0.25, "mults": [1.22, 1.55, 2.0, 2.65, 3.6, 5.0, 7.2]},
    "hard": {"risk": 0.40, "mults": [1.5, 2.3, 3.6, 5.8, 9.5, 16.0, 28.0]},
    "hardcore": {"risk": 0.60, "mults": [2.2, 5.0, 11.5, 26.0, 60.0, 135.0, 220.0]},
}

GIFTS = {
    "bear": {"title": "Мишка", "price": 15, "nft": False, "icon": "🧸"},
    "heart": {"title": "Сердце", "price": 15, "nft": False, "icon": "💝"},
    "rose": {"title": "Роза", "price": 25, "nft": False, "icon": "🌹"},
    "gift": {"title": "Подарок", "price": 25, "nft": False, "icon": "🎁"},
    "cake": {"title": "Торт", "price": 50, "nft": False, "icon": "🎂"},
    "rocket": {"title": "Ракета", "price": 50, "nft": False, "icon": "🚀"},
    "trophy": {"title": "Кубок", "price": 100, "nft": False, "icon": "🏆"},
    "diamond": {"title": "Бриллиант", "price": 100, "nft": False, "icon": "💎"},
    "nft_lolpop": {"title": "Lol Pop NFT", "price": 150, "nft": True, "icon": "🍭"},
    "nft_calendar": {"title": "Calendar NFT", "price": 180, "nft": True, "icon": "📅"},
    "nft_hat": {"title": "Top Hat NFT", "price": 350, "nft": True, "icon": "🎩"},
    "nft_watch": {"title": "Swiss Watch NFT", "price": 550, "nft": True, "icon": "⌚"},
    "nft_cap": {"title": "Durov Cap NFT", "price": 2500, "nft": True, "icon": "🧢"},
    "nft_pepe": {"title": "Plush Pepe NFT", "price": 8500, "nft": True, "icon": "🐸"},
}

CASES = {
    "free": {"title": "Бесплатный (24ч)", "cost": 0, "cur": "stars", "badge": "FREE", "theme": "green", "rewards": [
        {"label": "1 ⭐", "type": "stars", "val": 1, "w": 60}, {"label": "2 ⭐", "type": "stars", "val": 2, "w": 25},
        {"label": "3 ⭐", "type": "stars", "val": 3, "w": 10}, {"label": "5 ⭐", "type": "stars", "val": 5, "w": 4.7},
        {"label": "🧸 Мишка", "type": "gift", "gkey": "bear", "val": "Мишка", "w": 0.3}]},
    "farm": {"title": "Фарм Кейс", "cost": 1, "cur": "stars", "badge": "1 ⭐", "theme": "red", "rewards": [
        {"label": "0 ⭐", "type": "stars", "val": 0, "w": 34}, {"label": "1 ⭐", "type": "stars", "val": 1, "w": 38},
        {"label": "2 ⭐", "type": "stars", "val": 2, "w": 20}, {"label": "3 ⭐", "type": "stars", "val": 3, "w": 6.5},
        {"label": "5 ⭐", "type": "stars", "val": 5, "w": 1.5}]},
    "rubcase": {"title": "Рублёвый", "cost": 15, "cur": "rub", "badge": "15 ₽", "theme": "emerald", "rewards": [
        {"label": "5 ₽", "type": "rub", "val": 5, "w": 42}, {"label": "15 ₽", "type": "rub", "val": 15, "w": 30},
        {"label": "30 ₽", "type": "rub", "val": 30, "w": 16}, {"label": "🧸 Мишка", "type": "gift", "gkey": "bear", "val": "Мишка", "w": 9},
        {"label": "75 ₽", "type": "rub", "val": 75, "w": 3}]},
    "toncase": {"title": "TON Case", "cost": 10, "cur": "stars", "badge": "10 ⭐", "theme": "cyan", "rewards": [
        {"label": "4 ⭐", "type": "stars", "val": 4, "w": 44}, {"label": "10 ⭐", "type": "stars", "val": 10, "w": 30},
        {"label": "🧸 Мишка", "type": "gift", "gkey": "bear", "val": "Мишка", "w": 16}, {"label": "🌹 Роза", "type": "gift", "gkey": "rose", "val": "Роза", "w": 7.5},
        {"label": "🚀 Ракета", "type": "gift", "gkey": "rocket", "val": "Ракета", "w": 2}, {"label": "💎 Бриллиант", "type": "gift", "gkey": "diamond", "val": "Бриллиант", "w": 0.5}]},
    "giftbox": {"title": "Gift Box", "cost": 15, "cur": "stars", "badge": "15 ⭐", "theme": "pink", "rewards": [
        {"label": "5 ⭐", "type": "stars", "val": 5, "w": 38}, {"label": "🧸 Мишка", "type": "gift", "gkey": "bear", "val": "Мишка", "w": 25},
        {"label": "💝 Сердце", "type": "gift", "gkey": "heart", "val": "Сердце", "w": 20}, {"label": "🌹 Роза", "type": "gift", "gkey": "rose", "val": "Роза", "w": 12},
        {"label": "🎂 Торт", "type": "gift", "gkey": "cake", "val": "Торт", "w": 5}]},
    "luxury": {"title": "Luxury NFT", "cost": 50, "cur": "stars", "badge": "NFT • 50 ⭐", "theme": "purple", "rewards": [
        {"label": "15 ⭐", "type": "stars", "val": 15, "w": 50}, {"label": "25 ⭐", "type": "stars", "val": 25, "w": 35},
        {"label": "🍭 Lol Pop", "type": "gift", "gkey": "nft_lolpop", "val": "Lol Pop NFT", "w": 8},
        {"label": "📅 Calendar", "type": "gift", "gkey": "nft_calendar", "val": "Calendar NFT", "w": 5},
        {"label": "🎩 Top Hat", "type": "gift", "gkey": "nft_hat", "val": "Top Hat NFT", "w": 2}]},
    "durov": {"title": "Durov Case", "cost": 150, "cur": "stars", "badge": "150 ⭐", "theme": "blue", "rewards": [
        {"label": "50 ⭐", "type": "stars", "val": 50, "w": 48}, {"label": "🏆 Кубок", "type": "gift", "gkey": "trophy", "val": "Кубок", "w": 25},
        {"label": "🎩 Top Hat", "type": "gift", "gkey": "nft_hat", "val": "Top Hat NFT", "w": 16},
        {"label": "⌚ Watch NFT", "type": "gift", "gkey": "nft_watch", "val": "Swiss Watch NFT", "w": 9},
        {"label": "🧢 Durov Cap", "type": "gift", "gkey": "nft_cap", "val": "Durov Cap NFT", "w": 2}]},
    "pepe": {"title": "Pepe Royal", "cost": 500, "cur": "stars", "badge": "500 ⭐", "theme": "gold", "rewards": [
        {"label": "150 ⭐", "type": "stars", "val": 150, "w": 50}, {"label": "⌚ Watch NFT", "type": "gift", "gkey": "nft_watch", "val": "Swiss Watch NFT", "w": 26},
        {"label": "🧢 Durov Cap", "type": "gift", "gkey": "nft_cap", "val": "Durov Cap NFT", "w": 15},
        {"label": "🐸 Plush Pepe", "type": "gift", "gkey": "nft_pepe", "val": "Plush Pepe NFT", "w": 9}]},
}

SCHEMA = """
create table if not exists users(
  id bigint primary key, username text, first_name text, avail int not null default 0,
  rub numeric(12,2) not null default 0, wagered int not null default 0,
  ref_by bigint, ref_paid bool not null default false, banned bool not null default false,
  last_free_case bigint not null default 0, sub_main bool not null default false,
  arena int not null default 0, created timestamptz not null default now()
);
alter table users add column if not exists first_name text;
alter table users add column if not exists rub numeric(12,2) not null default 0;
alter table users add column if not exists wagered int not null default 0;
alter table users add column if not exists last_free_case bigint not null default 0;
alter table users add column if not exists sub_main bool not null default false;
alter table users add column if not exists arena int not null default 0;
create table if not exists inventory(id serial primary key, user_id bigint, gift_key text, title text, price int, status text default 'active', created timestamptz default now());
create table if not exists tasks(id serial primary key, owner_id bigint, chat text, title text, total int, left_count int, active bool default true);
create table if not exists completions(task_id int, user_id bigint, primary key(task_id, user_id));
create table if not exists payments(charge_id text primary key, user_id bigint, stars int);
create table if not exists ton_txs(tx_hash text primary key, user_id bigint, ton_amount numeric, stars int);
create table if not exists requests(id serial primary key, user_id bigint, kind text, item text, title text, price int, status text default 'new', created timestamptz default now());
create table if not exists history(id serial primary key, user_id bigint, amount int, reason text, created timestamptz default now());
create table if not exists promos(code text primary key, reward int, uses_left int);
create table if not exists promo_uses(code text, user_id bigint, primary key(code, user_id));
create table if not exists drops(id serial primary key, user_name text, prize text, source text, created timestamptz default now());
"""

router = Router()
db: asyncpg.Pool
bot_inst: Bot
bg = set()
cow_games, crash_games = {}, {}
admin_wait = {}
pvp = {"round_id": 1, "bets": [], "end_ts": 0, "last": None}
COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]

def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t, web_app=WebAppInfo(url=d[4:])) if d.startswith("web:") else
        InlineKeyboardButton(text=t, url=d[4:]) if d.startswith("url:") else
        InlineKeyboardButton(text=t, callback_data=d) for t, d in r] for r in rows])

def admin_kb():
    return kb(
        [("📊 Статистика", "adm:stats"), ("🎁 Заявки на вывод", "adm:reqs")],
        [("🎟 Создать промокод", "adm:promo"), ("📢 Рассылка", "adm:cast")],
    )

async def is_member(chat: str, uid: int) -> bool:
    try:
        m = await bot_inst.get_chat_member(chat, uid)
        return m.status in ("member", "administrator", "creator") or (m.status == "restricted" and getattr(m, "is_member", False))
    except Exception:
        return False

async def log(con, uid: int, amt: int, reason: str):
    await con.execute("insert into history(user_id, amount, reason) values($1,$2,$3)", uid, amt, reason)

async def add_drop(con, name: str, prize: str, src: str):
    await con.execute("insert into drops(user_name, prize, source) values($1,$2,$3)", (name or "Игрок")[:15], prize, src)
    await con.execute("delete from drops where id not in (select id from drops order by id desc limit 10)")

async def notify_new_user(uid: int, uname: str, fname: str, ref: int | None):
    try:
        u_tag = f"@{uname}" if uname else "без юзернейма"
        r_txt = f" | Реф от: `{ref}`" if ref else ""
        await bot_inst.send_message(ADMIN_ID, f"🆕 **Новый юзер!**\n👤 {fname} ({u_tag})\n🆔 `{uid}`{r_txt}", parse_mode="Markdown")
    except Exception:
        pass

def verify(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        p = dict(parse_qsl(init_data, strict_parsing=True))
        h = p.pop("hash", None)
        if not h:
            return None
        dcs = chr(10).join(f"{k}={v}" for k, v in sorted(p.items()))
        sk = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        return json.loads(p.get("user", "{}")) if hmac.compare_digest(hmac.new(sk, dcs.encode(), hashlib.sha256).hexdigest(), h) else None
    except Exception:
        return None

class Guard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = data.get("event_from_user")
        if u and not (isinstance(event, Message) and event.successful_payment):
            if await db.fetchval("select banned from users where id=$1", u.id):
                return
        return await handler(event, data)

@router.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject):
    arg = command.args or ""
    ref = int(arg[3:]) if arg.startswith("ref") and arg[3:].isdigit() and int(arg[3:]) != m.from_user.id else None
    if ref and not await db.fetchval("select 1 from users where id=$1", ref):
        ref = None
    is_new = not await db.fetchval("select 1 from users where id=$1", m.from_user.id)
    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username, first_name, ref_by) values($1,$2,$3,$4) "
            "on conflict(id) do update set username=excluded.username, first_name=excluded.first_name",
            m.from_user.id, m.from_user.username, m.from_user.first_name, ref
        )
        if is_new and ref:
            await con.execute("update users set avail = avail + $1 where id=$2", REF_BONUS, ref)
            await log(con, ref, REF_BONUS, f"Реферал +{REF_BONUS} ⭐")
    if is_new:
        await notify_new_user(m.from_user.id, m.from_user.username or "", m.from_user.first_name or "Игрок", ref)
    if STICKER:
        try:
            await m.answer_sticker(STICKER)
        except Exception:
            pass
    await m.answer(
        f"⭐ **StarUp** — кейсы, NFT, Коровка, Краш, Апгрейд и PvP Арена!\nВывод: @{SUPPORT}",
        reply_markup=kb([("🚀 Открыть StarUp", f"web:{BASE_URL}/app")], [("💬 Поддержка", f"url:https://t.me/{SUPPORT}")]),
        parse_mode="Markdown"
    )

@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"Твой ID: `{m.from_user.id}`\nADMIN_ID: `{ADMIN_ID}`", parse_mode="Markdown")

@router.message(Command("admin"))
async def cmd_admin(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    admin_wait.pop(m.from_user.id, None)
    await m.answer("👑 **Админ-панель StarUp**", reply_markup=admin_kb(), parse_mode="Markdown")

@router.callback_query(F.data.startswith("adm:"))
async def cb_admin(q: CallbackQuery):
    if q.from_user.id != ADMIN_ID:
        return
    act = q.data.split(":")[1]
    if act == "stats":
        tot = await db.fetchval("select count(*) from users")
        day = await db.fetchval("select count(*) from users where created > now() - interval '24 hours'")
        wag = await db.fetchval("select coalesce(sum(wagered),0) from users")
        reqs = await db.fetchval("select count(*) from requests where status='new'")
        await q.message.answer(f"📊 **Статистика:**\n👥 Всего юзеров: **{tot}** (+{day} за 24ч)\n🎰 Общий оборот: **{wag} ⭐**\n🎁 Новых заявок: **{reqs}**", parse_mode="Markdown")
    elif act == "reqs":
        rows = await db.fetch("select id, user_id, title, price from requests where status='new' order by id asc limit 10")
        if not rows:
            return await q.message.answer("✅ Новых заявок на вывод нет.")
        for r in rows:
            await q.message.answer(f"🎁 Заявка **#{r['id']}** | Юзер: `{r['user_id']}`\nПредмет: **{r['title']}** ({r['price']} ⭐)", reply_markup=kb([("✅ Выполнено", f"reqdone:{r['id']}")]), parse_mode="Markdown")
    elif act == "promo":
        admin_wait[q.from_user.id] = "promo"
        await q.message.answer("Введи промокод в формате: `КОД НАГРАДА АКТИВАЦИИ`\nПример: `RUBUP 2 50`", parse_mode="Markdown")
    elif act == "cast":
        admin_wait[q.from_user.id] = "cast"
        await q.message.answer("Отправь сообщение для рассылки всем игрокам (или /cancel для отмены):")
    await q.answer()

@router.callback_query(F.data.startswith("reqdone:"))
async def cb_reqdone(q: CallbackQuery):
    if q.from_user.id != ADMIN_ID:
        return
    rid = int(q.data.split(":")[1])
    await db.execute("update requests set status='done' where id=$1", rid)
    await q.message.edit_text(f"✅ Заявка **#{rid}** закрыта!", parse_mode="Markdown")
    await q.answer()

@router.message(Command("promo"))
async def cmd_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    p = (m.text or "").split()
    if len(p) != 4 or not p[2].isdigit() or not p[3].isdigit():
        return await m.answer("Формат: `/promo КОД НАГРАДА АКТИВАЦИИ`", parse_mode="Markdown")
    code, rew, uses = p[1].upper(), int(p[2]), int(p[3])
    await db.execute("insert into promos(code,reward,uses_left) values($1,$2,$3) on conflict(code) do update set reward=$2, uses_left=$3", code, rew, uses)
    await m.answer(f"🎟 Промокод `{code}` (+{rew} ⭐, {uses} акт.) создан!", parse_mode="Markdown")

@router.message(Command("give"))
async def cmd_give(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    p = (m.text or "").split()
    if len(p) == 3 and p[1].isdigit() and p[2].lstrip("-").isdigit():
        uid, amt = int(p[1]), int(p[2])
        async with db.acquire() as con:
            await con.execute("update users set avail = avail + $1 where id=$2", amt, uid)
            await log(con, uid, amt, f"Админ +{amt} ⭐")
        await m.answer(f"✅ Начислено {amt} ⭐ юзеру `{uid}`", parse_mode="Markdown")

@router.message(Command("addtask"))
async def cmd_addtask(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    p = (m.text or "").split(maxsplit=3)
    if len(p) >= 3 and p[2].isdigit():
        title = p[3] if len(p) > 3 else f"Подписка на {p[1]}"
        await db.execute("insert into tasks(owner_id,chat,title,total,left_count) values($1,$2,$3,$4,$4)", ADMIN_ID, p[1], title, int(p[2]))
        await m.answer(f"✅ Задание добавлено: {title}")

@router.message(F.from_user.id == ADMIN_ID)
async def admin_text_handler(m: Message):
    state = admin_wait.get(m.from_user.id)
    if not state:
        return
    if m.text == "/cancel":
        admin_wait.pop(m.from_user.id, None)
        return await m.answer("❌ Отменено.")
    if state == "promo" and m.text:
        p = m.text.split()
        if len(p) == 3 and p[1].isdigit() and p[2].isdigit():
            admin_wait.pop(m.from_user.id, None)
            code, rew, uses = p[0].upper(), int(p[1]), int(p[2])
            await db.execute("insert into promos(code,reward,uses_left) values($1,$2,$3) on conflict(code) do update set reward=$2, uses_left=$3", code, rew, uses)
            await m.answer(f"🎟 Промокод `{code}` (+{rew} ⭐, {uses} акт.) создан!", parse_mode="Markdown")
    elif state == "cast":
        admin_wait.pop(m.from_user.id, None)
        uids = [r["id"] for r in await db.fetch("select id from users where banned=false")]
        ok = 0
        for uid in uids:
            try:
                await m.copy_to(uid)
                ok += 1
            except Exception:
                pass
            await asyncio.sleep(0.05)
        await m.answer(f"📢 Рассылка завершена: доставлено **{ok}/{len(uids)}**", parse_mode="Markdown")

@router.pre_checkout_query()
async def pre_chk(q: PreCheckoutQuery):
    await q.answer(ok=True)

@router.message(F.successful_payment)
async def ok_pay(m: Message):
    pay, uid = m.successful_payment, m.from_user.id
    pl = pay.invoice_payload
    if pl.startswith("topup:"):
        stars = int(pl.split(":")[1])
        async with db.acquire() as con:
            async with con.transaction():
                if not await con.fetchval("insert into payments(charge_id,user_id,stars) values($1,$2,$3) on conflict do nothing returning charge_id", pay.telegram_payment_charge_id, uid, stars):
                    return
                await con.execute("update users set avail = avail + $1 where id=$2", stars, uid)
                await log(con, uid, stars, f"Пополнение +{stars} ⭐")
        await m.answer(f"✅ Зачислено **+{stars} ⭐**!", parse_mode="Markdown")
    elif pl.startswith("nft_fee:"):
        inv_id = int(pl.split(":")[1])
        async with db.acquire() as con:
            async with con.transaction():
                if not await con.fetchval("insert into payments(charge_id,user_id,stars) values($1,$2,$3) on conflict do nothing returning charge_id", pay.telegram_payment_charge_id, uid, pay.total_amount):
                    return
                it = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", inv_id, uid)
                if not it:
                    return
                await con.execute("update inventory set status='withdrawn' where id=$1", inv_id)
                rid = await con.fetchval("insert into requests(user_id,kind,item,title,price) values($1,'nft_xtr',$2,$3,$4) returning id", uid, it["gift_key"], it["title"], pay.total_amount)
        await m.answer(f"✅ Заявка на вывод NFT **#{rid}** создана! Напиши @{SUPPORT}", parse_mode="Markdown")
        await bot_inst.send_message(ADMIN_ID, f"💎 Вывод NFT **#{rid}** от `{uid}`: **{it['title']}**", parse_mode="Markdown")

async def ton_loop():
    url = f"https://toncenter.com/api/v2/getTransactions?address={WALLET}&limit=20"
    async with aiohttp.ClientSession() as s:
        while True:
            try:
                async with s.get(url, timeout=15) as r:
                    if r.status == 200:
                        for tx in (await r.json()).get("result", []):
                            h = tx.get("transaction_id", {}).get("hash")
                            msg = tx.get("in_msg", {})
                            val = int(msg.get("value", 0))
                            com = (msg.get("message") or "").strip()
                            if h and val > 0 and com.startswith("star") and com[4:].isdigit():
                                uid = int(com[4:])
                                st = max(1, int(round((val / 1e9) * TON_RATE)))
                                async with db.acquire() as con:
                                    async with con.transaction():
                                        if not await con.fetchval("select 1 from ton_txs where tx_hash=$1", h) and await con.fetchval("select 1 from users where id=$1", uid):
                                            await con.execute("insert into ton_txs values($1,$2,$3,$4)", h, uid, val / 1e9, st)
                                            await con.execute("update users set avail = avail + $1 where id=$2", st, uid)
                                            await log(con, uid, st, f"TON +{st} ⭐")
            except Exception:
                pass
            await asyncio.sleep(20)

async def run_pvp():
    await asyncio.sleep(ARENA_WAIT)
    bets, rid = list(pvp["bets"]), pvp["round_id"]
    pvp["bets"].clear(); pvp["end_ts"] = 0; pvp["round_id"] += 1
    uids = list({b["uid"] for b in bets})
    if len(uids) < 2:
        for b in bets:
            await db.execute("update users set avail = avail + $1, arena = 0 where id=$2", b["amount"], b["uid"])
        return
    tot = sum(b["amount"] for b in bets)
    deg = round(random.uniform(0, 360), 2)
    cur, slices, win_b = 0.0, [], bets[-1]
    for b in bets:
        span = (b["amount"] / tot) * 360.0
        slices.append({"uid": b["uid"], "name": b["name"], "amount": b["amount"], "color": b["color"], "startDeg": round(cur, 2), "endDeg": round(cur + span, 2)})
        if cur <= deg < cur + span:
            win_b = b
        cur += span
    prize = tot - max(1, int(tot * 0.1))
    pvp["last"] = {"roundId": rid, "winnerId": win_b["uid"], "name": win_b["name"], "prize": prize, "stopDeg": deg, "slices": slices}
    async with db.acquire() as con:
        async with con.transaction():
            await con.execute("update users set arena = 0 where id = any($1::bigint[])", uids)
            await con.execute("update users set avail = avail + $1 where id=$2", prize, win_b["uid"])
            await log(con, win_b["uid"], prize, f"PvP Арена +{prize} ⭐")
            await add_drop(con, win_b["name"], f"{prize} ⭐", "PvP Арена")

async def serve_app(r: web.Request):
    return web.FileResponse("webapp/index.html")

async def api_state(r: web.Request):
    b = await r.json()
    u_tg = verify(b.get("initData", ""))
    if not u_tg:
        return web.json_response({"ok": False}, status=401)
    uid, uname, fname = int(u_tg["id"]), u_tg.get("username"), u_tg.get("first_name", "Игрок")
    is_new = not await db.fetchval("select 1 from users where id=$1", uid)
    async with db.acquire() as con:
        await con.execute("insert into users(id,username,first_name) values($1,$2,$3) on conflict(id) do update set username=$2, first_name=$3", uid, uname, fname)
        u = await con.fetchrow("select * from users where id=$1", uid)
        t_rows = await con.fetch("select id, chat, title from tasks where active=true and left_count>0 and not exists(select 1 from completions c where c.task_id=tasks.id and c.user_id=$1)", uid)
        d_rows = await con.fetch("select id, user_name, prize, source from drops where created > now() - interval '24 hours' order by id desc limit 10")
        i_rows = await con.fetch("select id, gift_key, title, price from inventory where user_id=$1 and status='active' order by id desc", uid)
        h_rows = await con.fetch("select amount, reason from history where user_id=$1 order by id desc limit 10", uid)
        lb_rows = await con.fetch("select first_name, wagered from users where wagered > 0 order by wagered desc limit 10")
        refs = await con.fetchval("select count(*) from users where ref_by=$1", uid)
    if is_new:
        await notify_new_user(uid, uname or "", fname, None)
    now = int(time.time())
    tasks = ([] if u["sub_main"] else [{"id": "main", "title": f"Подписка на {CHANNEL}", "url": f"https://t.me/{CHANNEL.lstrip('@')}", "reward": REWARD, "required": True}])
    tasks += [{"id": str(x["id"]), "title": x["title"], "url": f"https://t.me/{x['chat'].lstrip('@')}", "reward": REWARD, "required": False} for x in t_rows]
    pot = sum(x["amount"] for x in pvp["bets"])
    inv = [{"id": x["id"], "giftKey": x["gift_key"], "title": x["title"], "price": x["price"], "isNft": GIFTS.get(x["gift_key"], {}).get("nft", False), "icon": GIFTS.get(x["gift_key"], {}).get("icon", "🎁"), "feeXtr": NFT_FEE if GIFTS.get(x["gift_key"], {}).get("nft", False) else 0} for x in i_rows]
    cg = cow_games.get(uid)
    cow_pub = {"active": True, "bet": cg["bet"], "mode": cg["mode"], "step": cg["step"], "curWin": int(round(cg["bet"] * COW_CFG[cg["mode"]]["mults"][cg["step"] - 1])) if cg["step"] > 0 else cg["bet"]} if cg else None
    return web.json_response({
        "ok": True,
        "user": {"id": uid, "name": fname, "username": uname or "", "avail": u["avail"], "stars": u["avail"], "rub": float(u["rub"]), "wagered": u["wagered"], "freeLeft": max(0, (u["last_free_case"] + 86400) - now), "subMain": u["sub_main"], "refsCount": refs},
        "cases": [{"id": k, "title": v["title"], "cost": v["cost"], "currency": v["cur"], "badge": v["badge"], "theme": v["theme"], "rewards": [x["label"] for x in v["rewards"]]} for k, v in CASES.items()],
        "giftsCatalog": GIFTS, "inventory": inv,
        "history": [{"amount": x["amount"], "reason": x["reason"]} for x in h_rows],
        "leaderboard": [{"name": x["first_name"] or "Игрок", "wagered": x["wagered"]} for x in lb_rows],
        "tasks": tasks, "cow": cow_pub, "cowCfg": {k: v["mults"] for k, v in COW_CFG.items()},
        "pvp": {"roundId": pvp["round_id"], "total": pot, "timeLeft": max(0, pvp["end_ts"] - now) if pvp["end_ts"] else 0, "players": [{"uid": x["uid"], "name": x["name"], "amount": x["amount"], "chance": round(x["amount"] / pot * 100, 1) if pot else 0, "color": x["color"]} for x in pvp["bets"]], "lastResult": pvp["last"]},
        "liveDrops": [{"id": x["id"], "user": x["user_name"], "prize": x["prize"], "source": x["source"]} for x in d_rows],
        "tonWallet": WALLET, "tonRate": TON_RATE, "starToRub": RUB_RATE, "support": SUPPORT
    })

async def api_exchange(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, d, amt = int(u_tg["id"]), b.get("direction", "stars_to_rub"), int(b.get("amount", 0))
    if amt < 1: return web.json_response({"ok": False, "error": "От 1"})
    async with db.acquire() as con:
        async with con.transaction():
            if d == "stars_to_rub":
                rub = round(amt * RUB_RATE, 2)
                if await con.execute("update users set avail=avail-$1, rub=rub+$2 where id=$3 and avail>=$1", amt, rub, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Не хватает ⭐"})
            else:
                rub = round(amt * RUB_RATE, 2)
                if await con.execute("update users set rub=rub-$1, avail=avail+$2 where id=$3 and rub>=$1", rub, amt, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Не хватает ₽"})
            row = await con.fetchrow("select avail, rub from users where id=$1", uid)
    return web.json_response({"ok": True, "avail": row["avail"], "rub": float(row["rub"])})

async def api_cow(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, fname, act = int(u_tg["id"]), u_tg.get("first_name", "Игрок"), b.get("action")
    if act == "start":
        if uid in cow_games: return web.json_response({"ok": False, "error": "Игра уже идёт"})
        bet, mode = int(b.get("bet", 1)), b.get("mode", "normal")
        if mode not in COW_CFG: mode = "normal"
        if bet < 1 or bet > 2000: return web.json_response({"ok": False, "error": "Ставка 1-2000 ⭐"})
        async with db.acquire() as con:
            async with con.transaction():
                if await con.execute("update users set avail=avail-$1, wagered=wagered+$1 where id=$2 and avail>=$1", bet, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Не хватает ⭐"})
                av = await con.fetchval("select avail from users where id=$1", uid)
        cow_games[uid] = {"bet": bet, "mode": mode, "step": 0}
        return web.json_response({"ok": True, "avail": av, "step": 0, "bet": bet, "mode": mode})
    g = cow_games.get(uid)
    if not g: return web.json_response({"ok": False, "error": "Нажми Старт"})
    cfg = COW_CFG[g["mode"]]
    if act == "step":
        st = g["step"]
        if random.random() < cfg["risk"]:
            cow_games.pop(uid, None)
            return web.json_response({"ok": True, "crashed": True, "step": st, "avail": await db.fetchval("select avail from users where id=$1", uid)})
        nst = st + 1
        win = int(round(g["bet"] * cfg["mults"][nst - 1]))
        if nst >= len(cfg["mults"]):
            cow_games.pop(uid, None)
            async with db.acquire() as con:
                await con.execute("update users set avail=avail+$1 where id=$2", win, uid)
                await add_drop(con, fname, f"{win} ⭐", "Коровка")
                av = await con.fetchval("select avail from users where id=$1", uid)
            return web.json_response({"ok": True, "crashed": False, "finished": True, "step": nst, "winAmount": win, "avail": av})
        g["step"] = nst
        return web.json_response({"ok": True, "crashed": False, "finished": False, "step": nst, "curWin": win, "avail": await db.fetchval("select avail from users where id=$1", uid)})
    elif act == "cashout":
        if g["step"] == 0: return web.json_response({"ok": False, "error": "Сделай 1 шаг"})
        win = int(round(g["bet"] * cfg["mults"][g["step"] - 1]))
        cow_games.pop(uid, None)
        async with db.acquire() as con:
            await con.execute("update users set avail=avail+$1 where id=$2", win, uid)
            await add_drop(con, fname, f"{win} ⭐", "Коровка")
            av = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "winAmount": win, "avail": av})
    return web.json_response({"ok": False})

async def api_crash(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, fname, act = int(u_tg["id"]), u_tg.get("first_name", "Игрок"), b.get("action")
    if act == "bet":
        bet = int(b.get("bet", 1))
        if bet < 1 or bet > 2000: return web.json_response({"ok": False, "error": "Ставка 1-2000 ⭐"})
        async with db.acquire() as con:
            if await con.execute("update users set avail=avail-$1, wagered=wagered+$1 where id=$2 and avail>=$1", bet, uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Не хватает ⭐"})
            av = await con.fetchval("select avail from users where id=$1", uid)
        cp = 1.00 if random.random() < 0.08 else round(min(50.0, max(1.05, 0.92 / random.random())), 2)
        crash_games[uid] = {"bet": bet, "cp": cp}
        return web.json_response({"ok": True, "crashPoint": cp, "avail": av})
    elif act == "cashout":
        g = crash_games.pop(uid, None)
        mult = round(float(b.get("mult", 1.0)), 2)
        if not g or mult > g["cp"] or mult < 1.01:
            return web.json_response({"ok": False, "error": "Ракета взорвалась!"})
        win = int(round(g["bet"] * mult))
        async with db.acquire() as con:
            await con.execute("update users set avail=avail+$1 where id=$2", win, uid)
            await add_drop(con, fname, f"{win} ⭐ (x{mult})", "Краш")
            av = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "winAmount": win, "avail": av})
    return web.json_response({"ok": False})

async def api_promo(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, code = int(u_tg["id"]), (b.get("code") or "").upper().strip()
    async with db.acquire() as con:
        async with con.transaction():
            p = await con.fetchrow("select * from promos where code=$1 for update", code)
            if not p or p["uses_left"] <= 0: return web.json_response({"ok": False, "error": "Неверный промокод"})
            if await con.fetchval("select 1 from promo_uses where code=$1 and user_id=$2", code, uid):
                return web.json_response({"ok": False, "error": "Уже активирован"})
            await con.execute("insert into promo_uses values($1,$2)", code, uid)
            await con.execute("update promos set uses_left=uses_left-1 where code=$1", code)
            await con.execute("update users set avail=avail+$1 where id=$2", p["reward"], uid)
            av = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": p["reward"], "avail": av})

async def api_open_case(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, fname, cid = int(u_tg["id"]), u_tg.get("first_name", "Игрок"), b.get("caseId")
    c = CASES.get(cid)
    if not c: return web.json_response({"ok": False, "error": "Нет кейса"})
    now = int(time.time())
    async with db.acquire() as con:
        async with con.transaction():
            u = await con.fetchrow("select * from users where id=$1 for update", uid)
            if cid == "free":
                if not u["sub_main"]: return web.json_response({"ok": False, "error": f"Подпишись на {CHANNEL}"})
                if u["last_free_case"] + 86400 > now: return web.json_response({"ok": False, "error": "Жди таймер"})
                await con.execute("update users set last_free_case=$1 where id=$2", now, uid)
            elif c["cur"] == "rub":
                if float(u["rub"]) < c["cost"]: return web.json_response({"ok": False, "error": "Не хватает ₽"})
                await con.execute("update users set rub=rub-$1, wagered=wagered+$2 where id=$3", c["cost"], int(c["cost"] / RUB_RATE), uid)
            else:
                if u["avail"] < c["cost"]: return web.json_response({"ok": False, "error": "Не хватает ⭐"})
                await con.execute("update users set avail=avail-$1, wagered=wagered+$1 where id=$2", c["cost"], uid)
            w = random.choices(c["rewards"], weights=[x["w"] for x in c["rewards"]], k=1)[0]
            if w["type"] == "stars" and w["val"] > 0:
                await con.execute("update users set avail=avail+$1 where id=$2", w["val"], uid)
                await add_drop(con, fname, w["label"], c["title"])
            elif w["type"] == "rub" and w["val"] > 0:
                await con.execute("update users set rub=rub+$1 where id=$2", w["val"], uid)
                await add_drop(con, fname, w["label"], c["title"])
            elif w["type"] == "gift":
                gi = GIFTS.get(w["gkey"], {"title": w["val"], "price": 15})
                await con.execute("insert into inventory(user_id,gift_key,title,price) values($1,$2,$3,$4)", uid, w["gkey"], gi["title"], gi["price"])
                await add_drop(con, fname, w["label"], c["title"])
            row = await con.fetchrow("select avail, rub from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": {"label": w["label"], "type": w["type"], "value": w["val"]}, "avail": row["avail"], "rub": float(row["rub"]), "allRewards": [x["label"] for x in c["rewards"]]})

async def api_inv(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, iid, act = int(u_tg["id"]), int(b.get("invId", 0)), b.get("action")
    async with db.acquire() as con:
        async with con.transaction():
            it = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", iid, uid)
            if not it: return web.json_response({"ok": False, "error": "Не найдено"})
            if act == "sell":
                await con.execute("update inventory set status='sold' where id=$1", iid)
                await con.execute("update users set avail=avail+$1 where id=$2", it["price"], uid)
                return web.json_response({"ok": True, "avail": await con.fetchval("select avail from users where id=$1", uid)})
            elif act == "withdraw":
                if GIFTS.get(it["gift_key"], {}).get("nft", False):
                    link = await bot_inst.create_invoice_link(title=f"Вывод {it['title']}", description=f"Комиссия {NFT_FEE} XTR", payload=f"nft_fee:{iid}", currency="XTR", prices=[LabeledPrice(label="NFT Fee", amount=NFT_FEE)])
                    return web.json_response({"ok": True, "needInvoice": True, "invoiceUrl": link})
                await con.execute("update inventory set status='withdrawn' where id=$1", iid)
                rid = await con.fetchval("insert into requests(user_id,kind,item,title,price) values($1,'gift',$2,$3,$4) returning id", uid, it["gift_key"], it["title"], it["price"])
                await bot_inst.send_message(ADMIN_ID, f"🎁 Заявка **#{rid}** от `{uid}`: **{it['title']}**", parse_mode="Markdown")
                return web.json_response({"ok": True, "needInvoice": False, "reqId": rid, "title": it["title"], "support": SUPPORT})
    return web.json_response({"ok": False})

async def api_direct_withdraw(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, gk = int(u_tg["id"]), b.get("giftKey", "bear")
    gi = GIFTS.get(gk)
    if not gi: return web.json_response({"ok": False, "error": "Нет подарка"})
    async with db.acquire() as con:
        async with con.transaction():
            if await con.execute("update users set avail=avail-$1 where id=$2 and avail>=$1", gi["price"], uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Не хватает ⭐"})
            iid = await con.fetchval("insert into inventory(user_id,gift_key,title,price,status) values($1,$2,$3,$4,'active') returning id", uid, gk, gi["title"], gi["price"])
            if gi["nft"]:
                link = await bot_inst.create_invoice_link(title=f"Вывод {gi['title']}", description=f"Комиссия {NFT_FEE} XTR", payload=f"nft_fee:{iid}", currency="XTR", prices=[LabeledPrice(label="NFT Fee", amount=NFT_FEE)])
                return web.json_response({"ok": True, "needInvoice": True, "invoiceUrl": link, "avail": await con.fetchval("select avail from users where id=$1", uid)})
            await con.execute("update inventory set status='withdrawn' where id=$1", iid)
            rid = await con.fetchval("insert into requests(user_id,kind,item,title,price) values($1,'direct',$2,$3,$4) returning id", uid, gk, gi["title"], gi["price"])
            await bot_inst.send_message(ADMIN_ID, f"🎁 Заявка **#{rid}** от `{uid}`: **{gi['title']}**", parse_mode="Markdown")
            return web.json_response({"ok": True, "needInvoice": False, "reqId": rid, "title": gi["title"], "avail": await con.fetchval("select avail from users where id=$1", uid), "support": SUPPORT})

async def api_upgrade(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, fname = int(u_tg["id"]), u_tg.get("first_name", "Игрок")
    src, bet, iid = b.get("source", "stars"), int(b.get("bet", 0)), int(b.get("invId", 0))
    ttype, mult, tgk = b.get("targetType", "mult"), float(b.get("mult", 2.0)), b.get("targetGiftKey", "bear")
    async with db.acquire() as con:
        async with con.transaction():
            if src == "gift":
                it = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", iid, uid)
                if not it: return web.json_response({"ok": False, "error": "Выбери подарок"})
                sval = it["price"]
                await con.execute("update inventory set status='upgraded' where id=$1", iid)
                await con.execute("update users set wagered=wagered+$1 where id=$2", sval, uid)
            else:
                if bet < 1 or bet > 5000: return web.json_response({"ok": False, "error": "Ставка 1-5000 ⭐"})
                if await con.execute("update users set avail=avail-$1, wagered=wagered+$1 where id=$2 and avail>=$1", bet, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Не хватает ⭐"})
                sval = bet
            if ttype == "gift":
                tg = GIFTS.get(tgk)
                if not tg or tg["price"] <= sval: return web.json_response({"ok": False, "error": "Цель должна быть дороже"})
                ch = round(min(82.0, max(2.0, 88.0 / (tg["price"] / sval))), 2)
                roll = random.uniform(0, 100); win = roll <= ch
                if win:
                    await con.execute("insert into inventory(user_id,gift_key,title,price) values($1,$2,$3,$4)", uid, tgk, tg["title"], tg["price"])
                    await add_drop(con, fname, tg["title"], "Апгрейд")
                wlab = tg["title"] if win else ""
            else:
                if mult not in (1.5, 2.0, 3.0, 5.0, 10.0): mult = 2.0
                ch = round(88.0 / mult, 2); roll = random.uniform(0, 100); win = roll <= ch
                pr = int(round(sval * mult)) if win else 0
                if win:
                    await con.execute("update users set avail=avail+$1 where id=$2", pr, uid)
                    await add_drop(con, fname, f"{pr} ⭐", "Апгрейд")
                wlab = f"+{pr} ⭐" if win else ""
            av = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "win": win, "chance": ch, "roll": round(roll, 2), "winLabel": wlab, "avail": av})

async def api_pvp(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, fname, bet = int(u_tg["id"]), (u_tg.get("first_name") or "Игрок")[:14], int(b.get("bet", 0))
    if bet < 1 or bet > 5000: return web.json_response({"ok": False, "error": "Ставка 1-5000 ⭐"})
    async with db.acquire() as con:
        if await con.execute("update users set avail=avail-$1, arena=arena+$1, wagered=wagered+$1 where id=$2 and avail>=$1", bet, uid) == "UPDATE 0":
            return web.json_response({"ok": False, "error": "Не хватает ⭐"})
        av = await con.fetchval("select avail from users where id=$1", uid)
    ex = next((x for x in pvp["bets"] if x["uid"] == uid), None)
    if ex: ex["amount"] += bet
    else: pvp["bets"].append({"uid": uid, "name": fname, "amount": bet, "color": COLORS[len(pvp["bets"]) % len(COLORS)]})
    if len({x["uid"] for x in pvp["bets"]}) >= 2 and pvp["end_ts"] == 0:
        pvp["end_ts"] = int(time.time()) + ARENA_WAIT
        t = asyncio.create_task(run_pvp()); bg.add(t); t.add_done_callback(bg.discard)
    return web.json_response({"ok": True, "avail": av})

async def api_task(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    uid, tid = int(u_tg["id"]), str(b.get("taskId", ""))
    if tid == "main":
        if not await is_member(CHANNEL, uid): return web.json_response({"ok": False, "error": f"Подпишись на {CHANNEL}"})
        async with db.acquire() as con:
            if await con.execute("update users set sub_main=true, avail=avail+$1 where id=$2 and sub_main=false", REWARD, uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Уже получено"})
            return web.json_response({"ok": True, "reward": REWARD, "avail": await con.fetchval("select avail from users where id=$1", uid)})
    if not tid.isdigit(): return web.json_response({"ok": False})
    tr = await db.fetchrow("select * from tasks where id=$1 and active=true", int(tid))
    if not tr or tr["left_count"] <= 0 or not await is_member(tr["chat"], uid):
        return web.json_response({"ok": False, "error": "Нет подписки"})
    async with db.acquire() as con:
        async with con.transaction():
            if not await con.fetchval("insert into completions values($1,$2) on conflict do nothing returning task_id", int(tid), uid):
                return web.json_response({"ok": False, "error": "Уже выполнено"})
            await con.execute("update tasks set left_count=left_count-1 where id=$1", int(tid))
            await con.execute("update users set avail=avail+$1 where id=$2", REWARD, uid)
            return web.json_response({"ok": True, "reward": REWARD, "avail": await con.fetchval("select avail from users where id=$1", uid)})

async def api_invoice(r: web.Request):
    b = await r.json(); u_tg = verify(b.get("initData", ""))
    if not u_tg: return web.json_response({"ok": False}, status=401)
    st = int(b.get("stars", 10))
    if st < 1 or st > 10000: return web.json_response({"ok": False, "error": "1-10000 ⭐"})
    bonus = min(10, st // 10)
    tot = st + bonus
    link = await bot_inst.create_invoice_link(title=f"Пополнение {tot} ⭐", description=f"{st} ⭐ + {bonus} ⭐ бонус", payload=f"topup:{tot}", currency="XTR", prices=[LabeledPrice(label=f"{tot} ⭐", amount=st)])
    return web.json_response({"ok": True, "invoiceUrl": link})

async def on_start(bot: Bot):
    global db
    db = await asyncpg.create_pool(DB_URL, min_size=1, max_size=5)
    async with db.acquire() as con:
        await con.execute(SCHEMA)
        await con.execute("update users set avail=avail+arena, arena=0 where arena>0")
    await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=SECRET)
    t = asyncio.create_task(ton_loop()); bg.add(t); t.add_done_callback(bg.discard)

def main():
    global bot_inst
    logging.basicConfig(level=logging.INFO)
    bot_inst = Bot(TOKEN)
    dp = Dispatcher()
    dp.update.outer_middleware(Guard())
    dp.include_router(router)
    dp.startup.register(on_start)
    app = web.Application()
    for p, fn in [("/api/state", api_state), ("/api/exchange", api_exchange), ("/api/cow", api_cow), ("/api/crash", api_crash), ("/api/promo", api_promo), ("/api/open_case", api_open_case), ("/api/inventory_action", api_inv), ("/api/direct_withdraw", api_direct_withdraw), ("/api/upgrade", api_upgrade), ("/api/pvp_bet", api_pvp), ("/api/check_task", api_task), ("/api/invoice", api_invoice)]:
        app.router.add_post(p, fn)
    app.router.add_get("/app", serve_app)
    SimpleRequestHandler(dispatcher=dp, bot=bot_inst, secret_token=SECRET).register(app, path="/webhook")
    setup_application(app, dp, bot=bot_inst)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))

if __name__ == "__main__":
    main()
