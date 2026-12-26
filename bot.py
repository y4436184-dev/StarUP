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
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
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

TOKEN = os.environ["BOT_TOKEN"]
DB_URL = os.environ["DATABASE_URL"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
SECRET = os.environ["WEBHOOK_SECRET"]

SUPPORT_USER = "cohoctb"
REQUIRED_CHANNEL = "@COHOCTbKANAL"
START_STICKER = os.getenv("START_STICKER", "")

TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_TO_STARS = 50
STAR_TO_RUB = 1.5
REWARD = 1
REF_BONUS = 1
ARENA_WAIT = 25
NFT_WITHDRAW_FEE_XTR = 25
COW_MULTS = [1.22, 1.55, 2.0, 2.65, 3.6, 5.0, 7.2]

GIFTS_CATALOG = {
    "bear": {"title": "Мишка", "price": 15, "is_nft": False, "icon": "🧸"},
    "heart": {"title": "Сердце", "price": 15, "is_nft": False, "icon": "💝"},
    "rose": {"title": "Роза", "price": 25, "is_nft": False, "icon": "🌹"},
    "gift": {"title": "Подарок", "price": 25, "is_nft": False, "icon": "🎁"},
    "cake": {"title": "Торт", "price": 50, "is_nft": False, "icon": "🎂"},
    "bouquet": {"title": "Букет", "price": 50, "is_nft": False, "icon": "💐"},
    "rocket": {"title": "Ракета", "price": 50, "is_nft": False, "icon": "🚀"},
    "trophy": {"title": "Кубок", "price": 100, "is_nft": False, "icon": "🏆"},
    "ring": {"title": "Кольцо", "price": 100, "is_nft": False, "icon": "💍"},
    "diamond": {"title": "Бриллиант", "price": 100, "is_nft": False, "icon": "💎"},
    "nft_lolpop": {"title": "Lol Pop NFT", "price": 150, "is_nft": True, "icon": "🍭"},
    "nft_calendar": {"title": "Desk Calendar NFT", "price": 180, "is_nft": True, "icon": "📅"},
    "nft_candle": {"title": "B-Day Candle NFT", "price": 200, "is_nft": True, "icon": "🕯️"},
    "nft_hat": {"title": "Top Hat NFT", "price": 350, "is_nft": True, "icon": "🎩"},
    "nft_watch": {"title": "Swiss Watch NFT", "price": 550, "is_nft": True, "icon": "⌚"},
    "nft_signet": {"title": "Signet Ring NFT", "price": 750, "is_nft": True, "icon": "💍"},
    "nft_cigar": {"title": "Vintage Cigar NFT", "price": 1100, "is_nft": True, "icon": "🍾"},
    "nft_cap": {"title": "Durov's Cap NFT", "price": 2500, "is_nft": True, "icon": "🧢"},
    "nft_pepe": {"title": "Plush Pepe NFT", "price": 8500, "is_nft": True, "icon": "🐸"},
}

CASE_CONFIG = {
    "free": {
        "title": "Бесплатный (24ч)", "cost": 0, "currency": "stars", "badge": "FREE", "theme": "green",
        "rewards": [
            {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 60.0},
            {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 25.0},
            {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 10.0},
            {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 4.7},
            {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 0.3},
        ],
    },
    "farm": {
        "title": "Фарм Кейс", "cost": 1, "currency": "stars", "badge": "1 ⭐", "theme": "red",
        "rewards": [
            {"label": "0 ⭐", "type": "stars", "value": 0, "weight": 34.0},
            {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 38.0},
            {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 20.0},
            {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 6.5},
            {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 1.5},
        ],
    },
    "rubcase": {
        "title": "Рублёвый Кейс", "cost": 15, "currency": "rub", "badge": "15 ₽", "theme": "emerald",
        "rewards": [
            {"label": "5 ₽", "type": "rub", "value": 5, "weight": 42.0},
            {"label": "15 ₽", "type": "rub", "value": 15, "weight": 30.0},
            {"label": "30 ₽", "type": "rub", "value": 30, "weight": 16.0},
            {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 9.0},
            {"label": "75 ₽", "type": "rub", "value": 75, "weight": 3.0},
        ],
    },
    "toncase": {
        "title": "TON Case", "cost": 10, "currency": "stars", "badge": "TON • 10 ⭐", "theme": "cyan",
        "rewards": [
            {"label": "4 ⭐", "type": "stars", "value": 4, "weight": 44.0},
            {"label": "10 ⭐", "type": "stars", "value": 10, "weight": 30.0},
            {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 16.0},
            {"label": "🌹 Роза", "type": "gift", "giftKey": "rose", "value": "Роза", "weight": 7.5},
            {"label": "🚀 Ракета", "type": "gift", "giftKey": "rocket", "value": "Ракета", "weight": 2.0},
            {"label": "💎 Бриллиант", "type": "gift", "giftKey": "diamond", "value": "Бриллиант", "weight": 0.5},
        ],
    },
    "giftbox": {
        "title": "Gift Box", "cost": 15, "currency": "stars", "badge": "15 ⭐", "theme": "pink",
        "rewards": [
            {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 38.0},
            {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 25.0},
            {"label": "💝 Сердце", "type": "gift", "giftKey": "heart", "value": "Сердце", "weight": 20.0},
            {"label": "🌹 Роза", "type": "gift", "giftKey": "rose", "value": "Роза", "weight": 12.0},
            {"label": "🎂 Торт", "type": "gift", "giftKey": "cake", "value": "Торт", "weight": 5.0},
        ],
    },
    "luxury": {
        "title": "Luxury NFT", "cost": 50, "currency": "stars", "badge": "NFT • 50 ⭐", "theme": "purple",
        "rewards": [
            {"label": "15 ⭐", "type": "stars", "value": 15, "weight": 50.0},
            {"label": "25 ⭐", "type": "stars", "value": 25, "weight": 35.0},
            {"label": "🍭 Lol Pop NFT", "type": "gift", "giftKey": "nft_lolpop", "value": "Lol Pop NFT", "weight": 8.0},
            {"label": "📅 Calendar NFT", "type": "gift", "giftKey": "nft_calendar", "value": "Desk Calendar NFT", "weight": 5.0},
            {"label": "🕯️ Candle NFT", "type": "gift", "giftKey": "nft_candle", "value": "B-Day Candle NFT", "weight": 2.0},
        ],
    },
    "durov": {
        "title": "Durov's Case", "cost": 150, "currency": "stars", "badge": "150 ⭐", "theme": "blue",
        "rewards": [
            {"label": "50 ⭐", "type": "stars", "value": 50, "weight": 48.0},
            {"label": "🏆 Кубок", "type": "gift", "giftKey": "trophy", "value": "Кубок", "weight": 25.0},
            {"label": "🎩 Top Hat NFT", "type": "gift", "giftKey": "nft_hat", "value": "Top Hat NFT", "weight": 16.0},
            {"label": "⌚ Watch NFT", "type": "gift", "giftKey": "nft_watch", "value": "Swiss Watch NFT", "weight": 9.0},
            {"label": "🧢 Durov's Cap", "type": "gift", "giftKey": "nft_cap", "value": "Durov's Cap NFT", "weight": 2.0},
        ],
    },
    "pepe": {
        "title": "Pepe Royal", "cost": 500, "currency": "stars", "badge": "VIP • 500 ⭐", "theme": "gold",
        "rewards": [
            {"label": "150 ⭐", "type": "stars", "value": 150, "weight": 50.0},
            {"label": "⌚ Watch NFT", "type": "gift", "giftKey": "nft_watch", "value": "Swiss Watch NFT", "weight": 26.0},
            {"label": "💍 Signet Ring", "type": "gift", "giftKey": "nft_signet", "value": "Signet Ring NFT", "weight": 15.0},
            {"label": "🍾 Vintage Cigar", "type": "gift", "giftKey": "nft_cigar", "value": "Vintage Cigar NFT", "weight": 7.5},
            {"label": "🐸 Plush Pepe", "type": "gift", "giftKey": "nft_pepe", "value": "Plush Pepe NFT", "weight": 1.5},
        ],
    },
}

SCHEMA = """
create table if not exists users(
  id bigint primary key, username text, first_name text,
  avail int not null default 0, rub numeric(12,2) not null default 0,
  ref_by bigint, ref_paid bool not null default false,
  banned bool not null default false, last_free_case bigint not null default 0,
  sub_main bool not null default false, arena int not null default 0,
  created timestamptz not null default now()
);
alter table users add column if not exists first_name text;
alter table users add column if not exists rub numeric(12,2) not null default 0;
alter table users add column if not exists last_free_case bigint not null default 0;
alter table users add column if not exists sub_main bool not null default false;
alter table users add column if not exists arena int not null default 0;

create table if not exists inventory(
  id serial primary key, user_id bigint not null, gift_key text not null,
  title text not null, price int not null, status text not null default 'active',
  created timestamptz not null default now()
);
create table if not exists tasks(
  id serial primary key, owner_id bigint, chat text not null,
  title text not null default 'Подписка на канал', total int not null,
  left_count int not null, active bool not null default true
);
create table if not exists completions(
  task_id int, user_id bigint, created timestamptz not null default now(),
  primary key(task_id, user_id)
);
create table if not exists payments(
  charge_id text primary key, user_id bigint, stars int
);
create table if not exists ton_txs(
  tx_hash text primary key, user_id bigint, ton_amount numeric, stars int,
  created timestamptz not null default now()
);
create table if not exists requests(
  id serial primary key, user_id bigint, kind text, item text, title text, price int,
  status text not null default 'new', created timestamptz not null default now()
);
create table if not exists history(
  id serial primary key, user_id bigint, amount int, reason text,
  created timestamptz not null default now()
);
create table if not exists promos(
  code text primary key, reward int not null, uses_left int not null,
  created timestamptz not null default now()
);
create table if not exists promo_uses(
  code text, user_id bigint, created timestamptz not null default now(),
  primary key(code, user_id)
);
create table if not exists drops(
  id serial primary key, user_name text not null, prize text not null,
  source text not null default 'Кейс', created timestamptz not null default now()
);
"""

router = Router()
db: asyncpg.Pool
bot_instance: Bot
background = set()
cow_games: dict[int, dict] = {}
pvp_pot = {"round_id": 1, "bets": [], "end_ts": 0, "last_result": None}
PVP_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]


def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=t, web_app=WebAppInfo(url=d[4:])) if d.startswith("web:")
            else InlineKeyboardButton(text=t, url=d[4:]) if d.startswith("url:")
            else InlineKeyboardButton(text=t, callback_data=d)
            for t, d in row
        ] for row in rows
    ])


def main_menu():
    return kb(
        [("🚀 Открыть StarUp", f"web:{BASE_URL}/app")],
        [("💬 Поддержка @cohoctb", f"url:https://t.me/{SUPPORT_USER}")],
    )


async def is_member(bot: Bot, chat: str, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat, user_id)
        return m.status in ("member", "administrator", "creator") or (m.status == "restricted" and getattr(m, "is_member", False))
    except Exception:
        return False


async def log(con, user_id: int, amount: int, reason: str):
    await con.execute("insert into history(user_id, amount, reason) values($1, $2, $3)", user_id, amount, reason)


async def add_live_drop(con, user_name: str, prize: str, source: str):
    await con.execute("insert into drops(user_name, prize, source) values($1, $2, $3)", (user_name or "Игрок")[:16], prize, source)
    await con.execute("delete from drops where id not in (select id from drops order by id desc limit 10)")


def verify_init_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = parsed.pop("hash", None)
        if not hash_val:
            return None
        nl = chr(10)
        data_check_string = nl.join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        return json.loads(parsed.get("user", "{}")) if hmac.compare_digest(calc_hash, hash_val) else None
    except Exception:
        return None


class Guard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        paid = isinstance(event, Message) and event.successful_payment
        if user and not paid and await db.fetchval("select banned from users where id=$1", user.id):
            return
        return await handler(event, data)


@router.message(CommandStart())
async def start(m: Message, command: CommandObject):
    ref = None
    arg = command.args or ""
    if arg.startswith("ref") and arg[3:].isdigit() and int(arg[3:]) != m.from_user.id:
        ref = await db.fetchval("select id from users where id=$1", int(arg[3:]))
    is_new = not await db.fetchval("select 1 from users where id=$1", m.from_user.id)
    start_bonus = REF_BONUS if (is_new and ref) else 0
    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username, first_name, avail, ref_by) values($1, $2, $3, $4, $5) "
            "on conflict(id) do update set username=excluded.username, first_name=excluded.first_name",
            m.from_user.id, m.from_user.username, m.from_user.first_name, start_bonus, ref
        )
        if start_bonus > 0:
            await log(con, m.from_user.id, start_bonus, "Реферальный бонус")
    if START_STICKER:
        try:
            await m.answer_sticker(START_STICKER)
        except Exception:
            pass
    await m.answer(
        f"⭐ **StarUp** — кейсы в ⭐ и ₽, реальные Telegram NFT, Коровка, Апгрейд и PvP-Арена!\nВывод призов: @{SUPPORT_USER}",
        reply_markup=main_menu(), parse_mode="Markdown"
    )


@router.message(Command("id"))
async def check_my_id(m: Message):
    await m.answer(f"Твой ID: `{m.from_user.id}`\nADMIN_ID: `{ADMIN_ID}`", parse_mode="Markdown")


@router.message(Command("promo"))
async def admin_create_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return await m.answer(f"⛔ Нет прав (твой ID: `{m.from_user.id}`).", parse_mode="Markdown")
    parts = (m.text or "").split()
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return await m.answer("Формат: `/promo КОД НАГРАДА АКТИВАЦИИ`", parse_mode="Markdown")
    code, reward, uses = parts[1].upper().strip(), int(parts[2]), int(parts[3])
    await db.execute(
        "insert into promos(code, reward, uses_left) values($1, $2, $3) "
        "on conflict(code) do update set reward=excluded.reward, uses_left=excluded.uses_left",
        code, reward, uses
    )
    await m.answer(f"🎟 Промокод `{code}` (+{reward} ⭐, {uses} акт.) создан!", parse_mode="Markdown")


@router.message(Command("give"))
async def admin_give_stars(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].lstrip("-").isdigit():
        return await m.answer("Формат: `/give USER_ID СУММА`", parse_mode="Markdown")
    target_id, amount = int(parts[1]), int(parts[2])
    async with db.acquire() as con:
        await con.execute("update users set avail = avail + $1 where id = $2", amount, target_id)
        await log(con, target_id, amount, f"Админ начисление ({amount} ⭐)")
    await m.answer(f"✅ Пользователю `{target_id}` начислено **{amount} ⭐**", parse_mode="Markdown")


@router.message(Command("addtask"))
async def admin_add_task(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 3 or not parts[2].isdigit():
        return await m.answer("Формат: `/addtask @channel 100 Название`", parse_mode="Markdown")
    chat, total = parts[1], int(parts[2])
    title = parts[3] if len(parts) > 3 else f"Подписка на {chat}"
    await db.execute("insert into tasks(owner_id, chat, title, total, left_count) values($1, $2, $3, $4, $4)", ADMIN_ID, chat, title, total)
    await m.answer(f"✅ Задание добавлено: {title}")


@router.message(F.sticker)
async def get_sticker_id(m: Message):
    if m.from_user.id == ADMIN_ID:
        await m.answer(f"ID стикера:\n`{m.sticker.file_id}`", parse_mode="Markdown")


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(m: Message):
    pay = m.successful_payment
    payload = pay.invoice_payload
    uid = m.from_user.id
    if payload.startswith("topup:"):
        stars = int(payload.split(":")[1])
        async with db.acquire() as con:
            async with con.transaction():
                if not await con.fetchval("insert into payments(charge_id, user_id, stars) values($1, $2, $3) on conflict do nothing returning charge_id", pay.telegram_payment_charge_id, uid, stars):
                    return
                await con.execute("update users set avail = avail + $1 where id = $2", stars, uid)
                await log(con, uid, stars, f"Пополнение Stars (+{stars} ⭐)")
        await m.answer(f"✅ Баланс пополнен на **+{stars} ⭐**!", parse_mode="Markdown")
    elif payload.startswith("nft_fee:"):
        inv_id = int(payload.split(":")[1])
        async with db.acquire() as con:
            async with con.transaction():
                if not await con.fetchval("insert into payments(charge_id, user_id, stars) values($1, $2, $3) on conflict do nothing returning charge_id", pay.telegram_payment_charge_id, uid, pay.total_amount):
                    return
                item = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", inv_id, uid)
                if not item:
                    return
                await con.execute("update inventory set status='withdrawn' where id=$1", inv_id)
                req_id = await con.fetchval("insert into requests(user_id, kind, item, title, price) values($1, 'nft_xtr', $2, $3, $4) returning id", uid, item["gift_key"], item["title"], pay.total_amount)
                await log(con, uid, 0, f"Вывод NFT ({item['title']}) #{req_id}")
        await m.answer(f"✅ Комиссия оплачена! Заявка на вывод NFT **#{req_id}** создана. Напиши @{SUPPORT_USER}!", parse_mode="Markdown")
        try:
            await bot_instance.send_message(ADMIN_ID, f"💎 Вывод NFT #{req_id} от `{uid}`: **{item['title']}**", parse_mode="Markdown")
        except Exception:
            pass


async def ton_watcher():
    api_url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=20"
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.get(api_url, timeout=15) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        for tx in data.get("result", []):
                            tx_hash = tx.get("transaction_id", {}).get("hash")
                            in_msg = tx.get("in_msg", {})
                            val_nano = int(in_msg.get("value", 0))
                            comment = (in_msg.get("message") or "").strip()
                            if tx_hash and val_nano > 0 and comment.startswith("star") and comment[4:].isdigit():
                                uid = int(comment[4:])
                                ton_val = val_nano / 1_000_000_000
                                stars_add = max(1, int(round(ton_val * TON_TO_STARS)))
                                async with db.acquire() as con:
                                    async with con.transaction():
                                        if not await con.fetchval("select 1 from ton_txs where tx_hash=$1", tx_hash) and await con.fetchval("select 1 from users where id=$1", uid):
                                            await con.execute("insert into ton_txs(tx_hash, user_id, ton_amount, stars) values($1, $2, $3, $4)", tx_hash, uid, ton_val, stars_add)
                                            await con.execute("update users set avail = avail + $1 where id = $2", stars_add, uid)
                                            await log(con, uid, stars_add, f"Пополнение TON (+{stars_add} ⭐)")
            except Exception:
                pass
            await asyncio.sleep(20)


async def run_pvp_pot():
    await asyncio.sleep(ARENA_WAIT)
    bets = list(pvp_pot["bets"])
    rid = pvp_pot["round_id"]
    pvp_pot["bets"].clear()
    pvp_pot["end_ts"] = 0
    pvp_pot["round_id"] += 1
    unique_uids = list({b["uid"] for b in bets})
    if len(unique_uids) < 2:
        for b in bets:
            async with db.acquire() as con:
                await con.execute("update users set avail = avail + $1, arena = 0 where id = $2", b["amount"], b["uid"])
        return
    total_bank = sum(b["amount"] for b in bets)
    stop_deg = round(random.uniform(0, 360), 2)
    cur_deg = 0.0
    slices = []
    winner_bet = bets[-1]
    for b in bets:
        span = (b["amount"] / total_bank) * 360.0
        start_d, end_d = cur_deg, cur_deg + span
        slices.append({"uid": b["uid"], "name": b["name"], "amount": b["amount"], "color": b["color"], "startDeg": round(start_d, 2), "endDeg": round(end_d, 2)})
        if start_d <= stop_deg < end_d:
            winner_bet = b
        cur_deg = end_d
    winner_id, winner_name = winner_bet["uid"], winner_bet["name"]
    prize = total_bank - max(1, int(total_bank * 0.1))
    pvp_pot["last_result"] = {"roundId": rid, "winnerId": winner_id, "name": winner_name, "prize": prize, "stopDeg": stop_deg, "slices": slices}
    async with db.acquire() as con:
        async with con.transaction():
            await con.execute("update users set arena = 0 where id = any($1::bigint[])", unique_uids)
            await con.execute("update users set avail = avail + $1 where id = $2", prize, winner_id)
            await log(con, winner_id, prize, f"PvP Арена (+{prize} ⭐)")
            await add_live_drop(con, winner_name, f"{prize} ⭐", "PvP Арена")


async def serve_app(request: web.Request):
    return web.FileResponse("webapp/index.html")


async def api_state(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid = int(tg_user["id"])
    uname, fname = tg_user.get("username"), tg_user.get("first_name", "Игрок")
    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username, first_name) values($1, $2, $3) "
            "on conflict(id) do update set username=excluded.username, first_name=excluded.first_name",
            uid, uname, fname
        )
        u = await con.fetchrow("select * from users where id=$1", uid)
        rows = await con.fetch("select t.id, t.chat, t.title from tasks t where t.active=true and t.left_count>0 and not exists(select 1 from completions c where c.task_id=t.id and c.user_id=$1)", uid)
        drop_rows = await con.fetch("select id, user_name, prize, source from drops where created > now() - interval '24 hours' order by id desc limit 10")
        inv_rows = await con.fetch("select id, gift_key, title, price from inventory where user_id=$1 and status='active' order by id desc", uid)
        hist_rows = await con.fetch("select amount, reason from history where user_id=$1 order by id desc limit 10", uid)
        refs_count = await con.fetchval("select count(*) from users where ref_by=$1", uid)

    now_ts = int(time.time())
    tasks_list = ([] if u["sub_main"] else [{"id": "main", "title": "Подписка на @COHOCTbKANAL", "url": "https://t.me/COHOCTbKANAL", "reward": REWARD, "required": True}])
    for r in rows:
        tasks_list.append({"id": str(r["id"]), "title": r["title"], "url": f"https://t.me/{r['chat'].lstrip('@')}", "reward": REWARD, "required": False})

    total_pot = sum(b["amount"] for b in pvp_pot["bets"])
    pvp_players = [{"uid": b["uid"], "name": b["name"], "amount": b["amount"], "chance": round((b["amount"] / total_pot) * 100, 1) if total_pot > 0 else 0, "color": b["color"]} for b in pvp_pot["bets"]]
    inv_list = []
    for r in inv_rows:
        ginfo = GIFTS_CATALOG.get(r["gift_key"], {})
        is_nft = bool(ginfo.get("is_nft", r["gift_key"].startswith("nft")))
        inv_list.append({"id": r["id"], "giftKey": r["gift_key"], "title": r["title"], "price": r["price"], "isNft": is_nft, "icon": ginfo.get("icon", "🎁"), "feeXtr": NFT_WITHDRAW_FEE_XTR if is_nft else 0})

    cow = cow_games.get(uid)
    cow_pub = {"active": True, "bet": cow["bet"], "step": cow["step"], "curWin": int(round(cow["bet"] * COW_MULTS[cow["step"] - 1])) if cow["step"] > 0 else cow["bet"]} if cow else None
    cases_pub = [{"id": cid, "title": c["title"], "cost": c["cost"], "currency": c["currency"], "badge": c["badge"], "theme": c["theme"], "rewards": [r["label"] for r in c["rewards"]]} for cid, c in CASE_CONFIG.items()]

    return web.json_response({
        "ok": True,
        "user": {"id": uid, "name": fname, "username": uname or "", "avail": u["avail"], "rub": float(u["rub"]), "freeLeft": max(0, (u["last_free_case"] + 86400) - now_ts), "subMain": u["sub_main"], "refsCount": refs_count},
        "cases": cases_pub, "giftsCatalog": GIFTS_CATALOG, "inventory": inv_list,
        "history": [{"amount": h["amount"], "reason": h["reason"]} for h in hist_rows],
        "tasks": tasks_list, "cow": cow_pub, "cowMults": COW_MULTS,
        "pvp": {"roundId": pvp_pot["round_id"], "total": total_pot, "timeLeft": max(0, pvp_pot["end_ts"] - now_ts) if pvp_pot["end_ts"] else 0, "players": pvp_players, "lastResult": pvp_pot["last_result"]},
        "liveDrops": [{"id": d["id"], "user": d["user_name"], "prize": d["prize"], "source": d["source"]} for d in drop_rows],
        "tonWallet": TON_WALLET, "tonRate": TON_TO_STARS, "starToRub": STAR_TO_RUB, "support": SUPPORT_USER
    })


async def api_exchange(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid = int(tg_user["id"])
    direction = body.get("direction", "stars_to_rub")
    amount = int(body.get("amount", 0))
    if amount < 1 or amount > 100000:
        return web.json_response({"ok": False, "error": "Укажи сумму от 1"})
    async with db.acquire() as con:
        async with con.transaction():
            if direction == "stars_to_rub":
                rub_add = round(amount * STAR_TO_RUB, 2)
                if await con.execute("update users set avail = avail - $1, rub = rub + $2 where id=$3 and avail >= $1", amount, rub_add, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                await log(con, uid, -amount, f"Обмен {amount} ⭐ -> {rub_add} ₽")
            else:
                rub_need = round(amount * STAR_TO_RUB, 2)
                if await con.execute("update users set rub = rub - $1, avail = avail + $2 where id=$3 and rub >= $1", rub_need, amount, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": f"Нужно {rub_need} ₽"})
                await log(con, uid, amount, f"Обмен {rub_need} ₽ -> {amount} ⭐")
            row = await con.fetchrow("select avail, rub from users where id=$1", uid)
    return web.json_response({"ok": True, "avail": row["avail"], "rub": float(row["rub"])})


async def api_cow(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, fname, action = int(tg_user["id"]), tg_user.get("first_name", "Игрок"), body.get("action")
    if action == "start":
        if uid in cow_games:
            return web.json_response({"ok": False, "error": "Забег уже идёт"})
        bet = int(body.get("bet", 1))
        if bet < 1 or bet > 2000:
            return web.json_response({"ok": False, "error": "Ставка от 1 до 2000 ⭐"})
        async with db.acquire() as con:
            async with con.transaction():
                if await con.execute("update users set avail = avail - $1 where id=$2 and avail >= $1", bet, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                await log(con, uid, -bet, f"Коровка (-{bet} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        cow_games[uid] = {"bet": bet, "step": 0}
        return web.json_response({"ok": True, "avail": new_avail, "step": 0, "bet": bet})

    game = cow_games.get(uid)
    if not game:
        return web.json_response({"ok": False, "error": "Сначала нажми Старт!"})
    if action == "step":
        step = game["step"]
        if random.random() < (0.25 + step * 0.013):
            cow_games.pop(uid, None)
            new_avail = await db.fetchval("select avail from users where id=$1", uid)
            return web.json_response({"ok": True, "crashed": True, "step": step, "avail": new_avail})
        next_step = step + 1
        cur_win = int(round(game["bet"] * COW_MULTS[next_step - 1]))
        if next_step >= len(COW_MULTS):
            cow_games.pop(uid, None)
            async with db.acquire() as con:
                async with con.transaction():
                    await con.execute("update users set avail = avail + $1 where id=$2", cur_win, uid)
                    await log(con, uid, cur_win, f"Коровка ФИНИШ (+{cur_win} ⭐)")
                    await add_live_drop(con, fname, f"{cur_win} ⭐", "Коровка")
                    new_avail = await con.fetchval("select avail from users where id=$1", uid)
            return web.json_response({"ok": True, "crashed": False, "finished": True, "step": next_step, "winAmount": cur_win, "avail": new_avail})
        game["step"] = next_step
        new_avail = await db.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "crashed": False, "finished": False, "step": next_step, "curWin": cur_win, "avail": new_avail})
    elif action == "cashout":
        if game["step"] == 0:
            return web.json_response({"ok": False, "error": "Сделай хотя бы 1 шаг!"})
        win_amount = int(round(game["bet"] * COW_MULTS[game["step"] - 1]))
        cow_games.pop(uid, None)
        async with db.acquire() as con:
            async with con.transaction():
                await con.execute("update users set avail = avail + $1 where id=$2", win_amount, uid)
                await log(con, uid, win_amount, f"Коровка (+{win_amount} ⭐)")
                await add_live_drop(con, fname, f"{win_amount} ⭐", "Коровка")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "winAmount": win_amount, "avail": new_avail})
    return web.json_response({"ok": False, "error": "Ошибка"})


async def api_promo(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, code = int(tg_user["id"]), (body.get("code") or "").upper().strip()
    async with db.acquire() as con:
        async with con.transaction():
            promo = await con.fetchrow("select * from promos where code=$1 for update", code)
            if not promo or promo["uses_left"] <= 0:
                return web.json_response({"ok": False, "error": "Промокод недействителен"})
            if await con.fetchval("select 1 from promo_uses where code=$1 and user_id=$2", code, uid):
                return web.json_response({"ok": False, "error": "Уже активирован"})
            await con.execute("insert into promo_uses(code, user_id) values($1, $2)", code, uid)
            await con.execute("update promos set uses_left = uses_left - 1 where code=$1", code)
            await con.execute("update users set avail = avail + $1 where id=$2", promo["reward"], uid)
            await log(con, uid, promo["reward"], f"Промокод {code} (+{promo['reward']} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": promo["reward"], "avail": new_avail})


async def api_open_case(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, fname, case_id = int(tg_user["id"]), tg_user.get("first_name", "Игрок"), body.get("caseId")
    cfg = CASE_CONFIG.get(case_id)
    if not cfg:
        return web.json_response({"ok": False, "error": "Кейс не найден"})
    now_ts = int(time.time())
    cur = cfg.get("currency", "stars")
    async with db.acquire() as con:
        async with con.transaction():
            u = await con.fetchrow("select * from users where id=$1 for update", uid)
            if case_id == "free":
                if not u["sub_main"]:
                    return web.json_response({"ok": False, "error": f"Подпишись на {REQUIRED_CHANNEL}!"})
                if u["last_free_case"] + 86400 > now_ts:
                    return web.json_response({"ok": False, "error": "Кейс перезаряжается"})
                await con.execute("update users set last_free_case=$1 where id=$2", now_ts, uid)
            elif cur == "rub":
                if float(u["rub"]) < cfg["cost"]:
                    return web.json_response({"ok": False, "error": f"Недостаточно ₽ (нужно {cfg['cost']} ₽)"})
                await con.execute("update users set rub = rub - $1 where id=$2", cfg["cost"], uid)
                await log(con, uid, 0, f"Кейс: {cfg['title']} (-{cfg['cost']} ₽)")
            else:
                if u["avail"] < cfg["cost"]:
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                await con.execute("update users set avail = avail - $1 where id=$2", cfg["cost"], uid)
                await log(con, uid, -cfg["cost"], f"Кейс: {cfg['title']}")
            rewards = cfg["rewards"]
            win = random.choices(rewards, weights=[r["weight"] for r in rewards], k=1)[0]
            if win["type"] == "stars" and win["value"] > 0:
                await con.execute("update users set avail = avail + $1 where id=$2", win["value"], uid)
                await log(con, uid, win["value"], f"Дроп ({cfg['title']}): {win['label']}")
                await add_live_drop(con, fname, win["label"], cfg["title"])
            elif win["type"] == "rub" and win["value"] > 0:
                await con.execute("update users set rub = rub + $1 where id=$2", win["value"], uid)
                await log(con, uid, 0, f"Дроп ({cfg['title']}): +{win['value']} ₽")
                await add_live_drop(con, fname, win["label"], cfg["title"])
            elif win["type"] == "gift":
                gkey = win.get("giftKey", "bear")
                ginfo = GIFTS_CATALOG.get(gkey, {"title": win["value"], "price": 15})
                await con.execute("insert into inventory(user_id, gift_key, title, price) values($1, $2, $3, $4)", uid, gkey, ginfo["title"], ginfo["price"])
                await log(con, uid, 0, f"Выбит подарок: {ginfo['title']}")
                await add_live_drop(con, fname, win["label"], cfg["title"])
            row = await con.fetchrow("select avail, rub from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": win, "avail": row["avail"], "rub": float(row["rub"]), "allRewards": [r["label"] for r in rewards]})


async def api_inventory_action(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, inv_id, action = int(tg_user["id"]), int(body.get("invId", 0)), body.get("action")
    async with db.acquire() as con:
        async with con.transaction():
            item = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", inv_id, uid)
            if not item:
                return web.json_response({"ok": False, "error": "Предмет не найден"})
            if action == "sell":
                await con.execute("update inventory set status='sold' where id=$1", inv_id)
                await con.execute("update users set avail = avail + $1 where id=$2", item["price"], uid)
                await log(con, uid, item["price"], f"Продажа: {item['title']} (+{item['price']} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
                return web.json_response({"ok": True, "avail": new_avail, "soldPrice": item["price"]})
            elif action == "withdraw":
                ginfo = GIFTS_CATALOG.get(item["gift_key"], {})
                is_nft = bool(ginfo.get("is_nft", item["gift_key"].startswith("nft")))
                if is_nft:
                    link = await bot_instance.create_invoice_link(
                        title=f"Вывод {item['title']}", description=f"Комиссия {NFT_WITHDRAW_FEE_XTR} Telegram Stars за вывод NFT",
                        payload=f"nft_fee:{inv_id}", currency="XTR", prices=[LabeledPrice(label="Комиссия NFT", amount=NFT_WITHDRAW_FEE_XTR)]
                    )
                    return web.json_response({"ok": True, "needInvoice": True, "invoiceUrl": link})
                await con.execute("update inventory set status='withdrawn' where id=$1", inv_id)
                req_id = await con.fetchval("insert into requests(user_id, kind, item, title, price) values($1, 'inv_gift', $2, $3, $4) returning id", uid, item["gift_key"], item["title"], item["price"])
                await log(con, uid, 0, f"Вывод подарка: {item['title']} (#{req_id})")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
                try:
                    await bot_instance.send_message(ADMIN_ID, f"🎁 Заявка #{req_id} от `{uid}`: **{item['title']}**", parse_mode="Markdown")
                except Exception:
                    pass
                return web.json_response({"ok": True, "needInvoice": False, "reqId": req_id, "title": item["title"], "avail": new_avail, "support": SUPPORT_USER})
    return web.json_response({"ok": False, "error": "Ошибка"})


async def api_upgrade(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, fname = int(tg_user["id"]), tg_user.get("first_name", "Игрок")
    source, bet, inv_id = body.get("source", "stars"), int(body.get("bet", 0)), int(body.get("invId", 0))
    target_type, mult, target_gift_key = body.get("targetType", "mult"), float(body.get("mult", 2.0)), body.get("targetGiftKey", "bear")
    async with db.acquire() as con:
        async with con.transaction():
            if source == "gift":
                inv_item = await con.fetchrow("select * from inventory where id=$1 and user_id=$2 and status='active' for update", inv_id, uid)
                if not inv_item:
                    return web.json_response({"ok": False, "error": "Подарок не найден"})
                stake_val, stake_label = inv_item["price"], inv_item["title"]
                await con.execute("update inventory set status='upgraded' where id=$1", inv_id)
            else:
                if bet < 1 or bet > 5000:
                    return web.json_response({"ok": False, "error": "Ставка от 1 до 5000 ⭐"})
                if await con.execute("update users set avail = avail - $1 where id=$2 and avail >= $1", bet, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                stake_val, stake_label = bet, f"{bet} ⭐"

            if target_type == "gift":
                t_gift = GIFTS_CATALOG.get(target_gift_key)
                if not t_gift or t_gift["price"] <= stake_val:
                    return web.json_response({"ok": False, "error": "Цель должна быть дороже ставки"})
                win_chance = round(min(82.0, max(2.0, 88.0 / (t_gift["price"] / stake_val))), 2)
                roll = random.uniform(0, 100)
                is_win = roll <= win_chance
                if is_win:
                    await con.execute("insert into inventory(user_id, gift_key, title, price) values($1, $2, $3, $4)", uid, target_gift_key, t_gift["title"], t_gift["price"])
                    await log(con, uid, 0, f"Апгрейд -> {t_gift['title']} ПОБЕДА!")
                    await add_live_drop(con, fname, t_gift["title"], "Апгрейд")
                    win_label = t_gift["title"]
                else:
                    await log(con, uid, 0, f"Апгрейд {stake_label} неудача")
                    win_label = ""
            else:
                if mult not in (1.5, 2.0, 3.0, 5.0, 10.0):
                    mult = 2.0
                win_chance = round(88.0 / mult, 2)
                roll = random.uniform(0, 100)
                is_win = roll <= win_chance
                prize = int(round(stake_val * mult)) if is_win else 0
                if is_win:
                    await con.execute("update users set avail = avail + $1 where id=$2", prize, uid)
                    await log(con, uid, prize, f"Апгрейд x{mult} (+{prize} ⭐)")
                    await add_live_drop(con, fname, f"{prize} ⭐", "Апгрейд")
                    win_label = f"+{prize} ⭐"
                else:
                    await log(con, uid, 0, f"Апгрейд x{mult} неудача")
                    win_label = ""
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "win": is_win, "chance": win_chance, "roll": round(roll, 2), "winLabel": win_label, "avail": new_avail})


async def api_cups(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, fname = int(tg_user["id"]), tg_user.get("first_name", "Игрок")
    bet, pick = int(body.get("bet", 1)), int(body.get("pick", 1))
    if bet not in (1, 2, 5, 10) or pick not in (1, 2, 3, 4):
        return web.json_response({"ok": False, "error": "Неверный выбор"})
    win_cup = random.randint(1, 4)
    is_win = (pick == win_cup)
    prize = bet * 2 if is_win else 0
    async with db.acquire() as con:
        async with con.transaction():
            if await con.execute("update users set avail = avail - $1 where id=$2 and avail >= $1", bet, uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            if is_win:
                await con.execute("update users set avail = avail + $1 where id=$2", prize, uid)
                await log(con, uid, bet, f"Стаканчики (+{prize} ⭐)")
                await add_live_drop(con, fname, f"{prize} ⭐", "Стаканчики")
            else:
                await log(con, uid, -bet, f"Стаканчики (-{bet} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "win": is_win, "winCup": win_cup, "prize": prize, "avail": new_avail})


async def api_pvp_bet(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, fname, bet = int(tg_user["id"]), (tg_user.get("first_name") or "Игрок")[:14], int(body.get("bet", 0))
    if bet < 1 or bet > 5000:
        return web.json_response({"ok": False, "error": "Ставка от 1 до 5000 ⭐"})
    async with db.acquire() as con:
        async with con.transaction():
            if await con.execute("update users set avail = avail - $1, arena = arena + $1 where id=$2 and avail >= $1", bet, uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
            await log(con, uid, -bet, f"PvP Арена (-{bet} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    existing = next((b for b in pvp_pot["bets"] if b["uid"] == uid), None)
    if existing:
        existing["amount"] += bet
    else:
        pvp_pot["bets"].append({"uid": uid, "name": fname, "amount": bet, "color": PVP_COLORS[len(pvp_pot["bets"]) % len(PVP_COLORS)]})
    if len({b["uid"] for b in pvp_pot["bets"]}) >= 2 and pvp_pot["end_ts"] == 0:
        pvp_pot["end_ts"] = int(time.time()) + ARENA_WAIT
        t = asyncio.create_task(run_pvp_pot())
        background.add(t)
        t.add_done_callback(background.discard)
    return web.json_response({"ok": True, "avail": new_avail})


async def api_check_task(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, task_id = int(tg_user["id"]), str(body.get("taskId", ""))
    if task_id == "main":
        if not await is_member(bot_instance, REQUIRED_CHANNEL, uid):
            return web.json_response({"ok": False, "error": f"Подпишись на {REQUIRED_CHANNEL}!"})
        async with db.acquire() as con:
            async with con.transaction():
                if await con.execute("update users set sub_main=true, avail=avail+$1 where id=$2 and sub_main=false", REWARD, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Уже получено"})
                await log(con, uid, REWARD, f"Подписка {REQUIRED_CHANNEL} (+{REWARD} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "reward": REWARD, "avail": new_avail})
    if not task_id.isdigit():
        return web.json_response({"ok": False, "error": "Ошибка"})
    tid = int(task_id)
    task_row = await db.fetchrow("select * from tasks where id=$1 and active=true", tid)
    if not task_row or task_row["left_count"] <= 0:
        return web.json_response({"ok": False, "error": "Задание закончилось"})
    if not await is_member(bot_instance, task_row["chat"], uid):
        return web.json_response({"ok": False, "error": "Нет подписки!"})
    async with db.acquire() as con:
        async with con.transaction():
            if not await con.fetchval("insert into completions(task_id, user_id) values($1, $2) on conflict do nothing returning task_id", tid, uid):
                return web.json_response({"ok": False, "error": "Уже выполнено"})
            await con.execute("update tasks set left_count = left_count - 1 where id=$1", tid)
            await con.execute("update users set avail = avail + $1 where id=$2", REWARD, uid)
            await log(con, uid, REWARD, f"Задание #{tid} (+{REWARD} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": REWARD, "avail": new_avail})


async def api_invoice(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    stars = int(body.get("stars", 10))
    if stars < 1 or stars > 10000:
        return web.json_response({"ok": False, "error": "От 1 до 10000 ⭐"})
    link = await bot_instance.create_invoice_link(
        title=f"Пополнение на {stars} ⭐", description=f"Зачисление {stars} ⭐ на баланс StarUp",
        payload=f"topup:{stars}", currency="XTR", prices=[LabeledPrice(label=f"{stars} ⭐", amount=stars)]
    )
    return web.json_response({"ok": True, "invoiceUrl": link})


async def on_startup(bot: Bot):
    global db
    db = await asyncpg.create_pool(DB_URL, min_size=1, max_size=5)
    async with db.acquire() as con:
        await con.execute(SCHEMA)
        await con.execute("update users set avail = avail + arena, arena = 0 where arena > 0")
    await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=SECRET)
    t = asyncio.create_task(ton_watcher())
    background.add(t)
    t.add_done_callback(background.discard)


async def on_shutdown(bot: Bot):
    if db:
        await db.close()


def main():
    global bot_instance
    logging.basicConfig(level=logging.INFO)
    bot_instance = Bot(TOKEN)
    dp = Dispatcher()
    dp.update.outer_middleware(Guard())
    dp.include_router(router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    app = web.Application()
    app.router.add_get("/app", serve_app)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/inventory_action", api_inventory_action)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cups", api_cups)
    app.router.add_post("/api/pvp_bet", api_pvp_bet)
    app.router.add_post("/api/check_task", api_check_task)
    app.router.add_post("/api/invoice", api_invoice)

    SimpleRequestHandler(dispatcher=dp, bot=bot_instance, secret_token=SECRET).register(app, path="/webhook")
    setup_application(app, dp, bot=bot_instance)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))


if __name__ == "__main__":
    main()
