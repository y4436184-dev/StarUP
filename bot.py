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
    CallbackQuery,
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
START_STICKER = os.getenv(
    "START_STICKER",
    "CAACAgIAAxkBAAEL9xJmX9z5q8v9_0gAAb1Y2x3Z4w5v6u7t8s9r0q1p2o3n4m5l6k7j8i9h0g"
)

TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_TO_STARS = 50

PRICE = 3
REWARD = 1          # +1 звезда за задание (как в Rub Up)
REF_BONUS = 1
REF_TASKS = 2
ARENA_WAIT = 45

CASE_CONFIG = {
    "free": {
        "title": "Бесплатный кейс",
        "cost": 0,
        "cooldown": 86400,
        "rewards": [
            {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 60.0},
            {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 25.0},
            {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 10.0},
            {"label": "4 ⭐", "type": "stars", "value": 4, "weight": 3.5},
            {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 1.2},
            {"label": "🧸 Мишка", "type": "gift", "value": "🧸 Мишка Telegram", "weight": 0.3},
        ],
    },
    "farm": {
        "title": "Фарм Кейс",
        "cost": 1,
        "cooldown": 0,
        "rewards": [
            {"label": "0 ⭐", "type": "stars", "value": 0, "weight": 50.0},
            {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 32.0},
            {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 14.0},
            {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 4.0},
        ],
    },
    "nft": {
        "title": "NFT Кейс",
        "cost": 50,
        "cooldown": 0,
        "rewards": [
            {"label": "10 ⭐", "type": "stars", "value": 10, "weight": 30.0},
            {"label": "15 ⭐", "type": "stars", "value": 15, "weight": 45.0},
            {"label": "20 ⭐", "type": "stars", "value": 20, "weight": 15.0},
            {"label": "💎 NFT Подарок", "type": "gift", "value": "💎 Эксклюзивный NFT", "weight": 10.0},
        ],
    },
}

WITHDRAW_ITEMS = {
    "bear": {"title": "🧸 Мишка Telegram", "price": 15},
    "heart": {"title": "💝 Сердце Telegram", "price": 15},
    "rose": {"title": "🌹 Роза Telegram", "price": 25},
    "ring": {"title": "💍 Кольцо Telegram", "price": 100},
}

SCHEMA = """
create table if not exists users(
  id bigint primary key,
  username text,
  first_name text,
  avail int not null default 0,
  pending int not null default 0,
  ref_by bigint,
  ref_paid bool not null default false,
  banned bool not null default false,
  last_free_case bigint not null default 0,
  sub_main bool not null default false,
  created timestamptz not null default now()
);
alter table users add column if not exists first_name text;
alter table users add column if not exists last_free_case bigint not null default 0;
alter table users add column if not exists sub_main bool not null default false;
alter table users add column if not exists arena int not null default 0;

create table if not exists tasks(
  id serial primary key,
  owner_id bigint,
  chat text not null,
  title text not null default 'Подписка на канал',
  total int not null,
  left_count int not null,
  active bool not null default true
);
alter table tasks add column if not exists title text not null default 'Подписка на канал';

create table if not exists completions(
  task_id int,
  user_id bigint,
  status text not null default 'done',
  created timestamptz not null default now(),
  primary key(task_id, user_id)
);

create table if not exists payments(
  charge_id text primary key,
  user_id bigint,
  stars int,
  task_id int,
  refunded bool not null default false
);

create table if not exists ton_txs(
  tx_hash text primary key,
  user_id bigint,
  ton_amount numeric,
  stars int,
  created timestamptz not null default now()
);

create table if not exists requests(
  id serial primary key,
  user_id bigint,
  kind text,
  item text,
  title text,
  price int,
  status text not null default 'new',
  created timestamptz not null default now()
);

create table if not exists history(
  id serial primary key,
  user_id bigint,
  amount int,
  reason text,
  created timestamptz not null default now()
);
"""

router = Router()
router.message.filter(F.chat.type == "private")
db: asyncpg.Pool
bot_instance: Bot
background = set()

# PvP Арена в памяти: {bet: {"players": {uid: name}, "end_ts": int}}
arena_rooms: dict[int, dict] = {
    2: {"players": {}, "end_ts": 0},
    5: {"players": {}, "end_ts": 0},
    10: {"players": {}, "end_ts": 0},
}


def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=t, web_app=WebAppInfo(url=d[4:])) if d.startswith("web:")
            else InlineKeyboardButton(text=t, url=d[4:]) if d.startswith("url:")
            else InlineKeyboardButton(text=t, callback_data=d)
            for t, d in row
        ]
        for row in rows
    ])


def main_menu():
    return kb(
        [("🚀 Открыть StarUp", f"web:{BASE_URL}/app")],
        [("👤 Профиль", "profile"), ("👥 Друзья", "ref")],
        [("🎁 Вывод призов", "withdraw_menu"), ("💬 Написать @cohoctb", f"url:https://t.me/{SUPPORT_USER}")],
    )


async def is_member(bot: Bot, chat: str, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat, user_id)
        return m.status in ("member", "administrator", "creator") or (
            m.status == "restricted" and getattr(m, "is_member", False)
        )
    except Exception:
        return False


async def log(con, user_id: int, amount: int, reason: str):
    await con.execute(
        "insert into history(user_id, amount, reason) values($1, $2, $3)",
        user_id, amount, reason
    )


def verify_init_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = parsed.pop("hash", None)
        if not hash_val:
            return None
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc_hash, hash_val):
            return None
        return json.loads(parsed.get("user", "{}"))
    except Exception:
        return None


class Guard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        paid = isinstance(event, Message) and event.successful_payment
        if user and not paid and await db.fetchval(
            "select banned from users where id=$1", user.id
        ):
            return
        return await handler(event, data)


# ---------- Команды бота ----------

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
            await log(con, m.from_user.id, start_bonus, "Бонус за старт по реферальной ссылке")

    try:
        await m.answer_sticker(START_STICKER)
    except Exception:
        pass

    welcome = (
        f"⭐ **Добро пожаловать в StarUp!**

"
        f"Открывай бесплатный кейс каждые 24 часа, крути **Фарм-кейс за 1 ⭐**, "
        f"выбивай **NFT**, побеждай в **Апгрейде** и **PvP-Арене**!

"
        f"🎁 Вывод всех подарков и призов — через @{SUPPORT_USER}"
    )
    if start_bonus > 0:
        welcome += f"

🎉 Тебе начислен приветственный бонус: **+{start_bonus} ⭐**!"

    await m.answer(welcome, reply_markup=main_menu(), parse_mode="Markdown")


@router.message(Command("sticker"))
async def get_sticker_id(m: Message):
    if m.from_user.id == ADMIN_ID and m.reply_to_message and m.reply_to_message.sticker:
        await m.answer(f"`{m.reply_to_message.sticker.file_id}`", parse_mode="Markdown")


@router.message(Command("addtask"))
async def admin_add_task(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split(maxsplit=3)
    if len(parts) < 3 or not parts[2].isdigit():
        return await m.answer("Формат: `/addtask @channel 100 Название канала`", parse_mode="Markdown")
    chat = parts[1]
    total = int(parts[2])
    title = parts[3] if len(parts) > 3 else f"Подписка на {chat}"
    await db.execute(
        "insert into tasks(owner_id, chat, title, total, left_count) values($1, $2, $3, $4, $4)",
        ADMIN_ID, chat, title, total
    )
    await m.answer(f"✅ Задание добавлено: {title} ({chat}) на {total} выполнений.")


@router.callback_query(F.data == "profile")
async def profile_cb(c: CallbackQuery):
    u = await db.fetchrow("select * from users where id=$1", c.from_user.id)
    if not u:
        return await c.answer("Нажми /start", show_alert=True)
    await c.message.answer(
        f"👤 **Профиль**
"
        f"🆔 ID: `{u['id']}`
"
        f"⭐ Баланс: **{u['avail']} ⭐**

"
        f"Пополнение, игры и кейсы доступны в приложении 👇",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data == "ref")
async def ref_cb(c: CallbackQuery, bot: Bot):
    me = await bot.me()
    cnt = await db.fetchval("select count(*) from users where ref_by=$1", c.from_user.id)
    link = f"https://t.me/{me.username}?start=ref{c.from_user.id}"
    await c.message.answer(
        f"👥 **Партнёрская программа**

"
        f"• Друг получает **+{REF_BONUS} ⭐** сразу при входе
"
        f"• Ты получаешь **+{REF_BONUS} ⭐**, когда друг выполнит {REF_TASKS} задания

"
        f"Приглашено друзей: **{cnt}**
"
        f"Твоя ссылка:
`{link}`",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data == "withdraw_menu")
async def withdraw_menu_cb(c: CallbackQuery):
    rows = [
        [(f"{v['title']} — {v['price']} ⭐", f"wd:{k}")]
        for k, v in WITHDRAW_ITEMS.items()
    ]
    rows.append([("💬 Написать @cohoctb", f"url:https://t.me/{SUPPORT_USER}")])
    await c.message.answer(
        f"🎁 **Вывод призов**

"
        f"Выбери подарок. После оформления заявки напиши @{SUPPORT_USER} и скинь номер заявки:",
        reply_markup=kb(*rows),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("wd:"))
async def withdraw_do_cb(c: CallbackQuery, bot: Bot):
    key = c.data.split(":")[1]
    item = WITHDRAW_ITEMS.get(key)
    if not item:
        return await c.answer()
    uid = c.from_user.id
    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1 where id = $2 and avail >= $1",
                item["price"], uid
            )
            if res == "UPDATE 0":
                return await c.answer("Недостаточно звёзд!", show_alert=True)
            req_id = await con.fetchval(
                "insert into requests(user_id, kind, item, title, price) "
                "values($1, 'gift', $2, $3, $4) returning id",
                uid, key, item["title"], item["price"]
            )
            await log(con, uid, -item["price"], f"Вывод подарка: {item['title']}")

    await c.message.answer(
        f"✅ **Заявка №{req_id} создана!**

"
        f"Приз: **{item['title']}**
"
        f"Чтобы получить подарок, напиши в ЛС @{SUPPORT_USER} и укажи номер заявки **#{req_id}**.",
        reply_markup=kb([("💬 Забрать у @cohoctb", f"url:https://t.me/{SUPPORT_USER}")]),
        parse_mode="Markdown",
    )
    try:
        uname = f"@{c.from_user.username}" if c.from_user.username else f"ID {uid}"
        await bot.send_message(
            ADMIN_ID,
            f"🎁 **Новая заявка на вывод #{req_id}**
"
            f"Игрок: {uname} (`{uid}`)
"
            f"Приз: {item['title']} ({item['price']} ⭐)",
            parse_mode="Markdown",
        )
    except Exception:
        pass
    await c.answer("Заявка оформлена!")


# ---------- Оплата Telegram Stars (XTR) ----------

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
                ins = await con.fetchval(
                    "insert into payments(charge_id, user_id, stars) "
                    "values($1, $2, $3) on conflict do nothing returning charge_id",
                    pay.telegram_payment_charge_id, uid, stars
                )
                if not ins:
                    return
                await con.execute("update users set avail = avail + $1 where id = $2", stars, uid)
                await log(con, uid, stars, f"Пополнение Telegram Stars (+{stars} ⭐)")
        await m.answer(f"✅ Баланс пополнен на **+{stars} ⭐**!", parse_mode="Markdown")


# ---------- Фоновые процессы: TON и PvP Арена ----------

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
                            if not tx_hash or val_nano <= 0:
                                continue
                            if comment.startswith("star") and comment[4:].isdigit():
                                uid = int(comment[4:])
                                ton_val = val_nano / 1_000_000_000
                                stars_add = max(1, int(round(ton_val * TON_TO_STARS)))
                                async with db.acquire() as con:
                                    async with con.transaction():
                                        exists = await con.fetchval(
                                            "select 1 from ton_txs where tx_hash=$1", tx_hash
                                        )
                                        u_exists = await con.fetchval(
                                            "select 1 from users where id=$1", uid
                                        )
                                        if not exists and u_exists:
                                            await con.execute(
                                                "insert into ton_txs(tx_hash, user_id, ton_amount, stars) "
                                                "values($1, $2, $3, $4)",
                                                tx_hash, uid, ton_val, stars_add
                                            )
                                            await con.execute(
                                                "update users set avail = avail + $1 where id = $2",
                                                stars_add, uid
                                            )
                                            await log(
                                                con, uid, stars_add,
                                                f"Пополнение TON ({ton_val:.3f} TON -> +{stars_add} ⭐)"
                                            )
                                            try:
                                                await bot_instance.send_message(
                                                    uid,
                                                    f"💎 Получен перевод **{ton_val:.3f} TON**!
"
                                                    f"На ваш баланс зачислено **+{stars_add} ⭐**.",
                                                    parse_mode="Markdown",
                                                )
                                            except Exception:
                                                pass
            except Exception as e:
                logging.warning(f"TON watcher error: {e}")
            await asyncio.sleep(20)


async def run_arena_room(bet: int):
    await asyncio.sleep(ARENA_WAIT)
    room = arena_rooms[bet]
    participants = list(room["players"].items())
    room["players"].clear()
    room["end_ts"] = 0

    if len(participants) < 2:
        for uid, _ in participants:
            async with db.acquire() as con:
                await con.execute(
                    "update users set avail = avail + $1, arena = 0 where id = $2", bet, uid
                )
        return

    winner_id, winner_name = random.choice(participants)
    total_bank = len(participants) * bet
    fee = max(1, int(total_bank * 0.1))
    prize = total_bank - fee
    uids = [u for u, _ in participants]

    async with db.acquire() as con:
        async with con.transaction():
            await con.execute(
                "update users set arena = 0 where id = any($1::bigint[])", uids
            )
            await con.execute(
                "update users set avail = avail + $1 where id = $2", prize, winner_id
            )
            await log(con, winner_id, prize, f"Победа на PvP Арене (+{prize} ⭐)")

    for uid, _ in participants:
        try:
            if uid == winner_id:
                await bot_instance.send_message(
                    uid, f"🏆 **Победа на PvP Арене!** Вы выиграли **+{prize} ⭐**!",
                    parse_mode="Markdown"
                )
            else:
                await bot_instance.send_message(
                    uid, f"⚔️ Раунд Арены завершён. Победитель ({winner_name}) забрал **{prize} ⭐**.",
                    parse_mode="Markdown"
                )
        except Exception:
            pass


# ---------- WebApp API ----------

async def serve_app(request: web.Request):
    return web.FileResponse("webapp/index.html")


async def api_state(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    uname = tg_user.get("username")
    fname = tg_user.get("first_name", "Игрок")

    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username, first_name) values($1, $2, $3) "
            "on conflict(id) do update set username=excluded.username, first_name=excluded.first_name",
            uid, uname, fname
        )
        u = await con.fetchrow("select * from users where id=$1", uid)
        rows = await con.fetch(
            "select t.id, t.chat, t.title from tasks t "
            "where t.active = true and t.left_count > 0 "
            "and not exists(select 1 from completions c where c.task_id=t.id and c.user_id=$1)",
            uid
        )

    now_ts = int(time.time())
    free_left = max(0, (u["last_free_case"] + 86400) - now_ts)

    tasks_list = []
    if not u["sub_main"]:
        tasks_list.append({
            "id": "main",
            "title": "Подписка на главный канал @COHOCTbKANAL",
            "url": "https://t.me/COHOCTbKANAL",
            "reward": REWARD,
            "required": True,
        })
    for r in rows:
        chat_clean = r["chat"].lstrip("@")
        tasks_list.append({
            "id": str(r["id"]),
            "title": r["title"],
            "url": f"https://t.me/{chat_clean}",
            "reward": REWARD,
            "required": False,
        })

    arenas_info = {}
    for bet, rdata in arena_rooms.items():
        arenas_info[str(bet)] = {
            "count": len(rdata["players"]),
            "joined": uid in rdata["players"],
            "timeLeft": max(0, rdata["end_ts"] - now_ts) if rdata["end_ts"] else 0,
            "players": list(rdata["players"].values())[:6],
        }

    return web.json_response({
        "ok": True,
        "user": {
            "id": uid,
            "name": fname,
            "avail": u["avail"],
            "freeLeft": free_left,
            "subMain": u["sub_main"],
        },
        "tasks": tasks_list,
        "arenas": arenas_info,
        "tonWallet": TON_WALLET,
        "tonRate": TON_TO_STARS,
        "support": SUPPORT_USER,
    })


async def api_open_case(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    case_id = body.get("caseId")
    cfg = CASE_CONFIG.get(case_id)
    if not cfg:
        return web.json_response({"ok": False, "error": "Неизвестный кейс"})

    now_ts = int(time.time())
    async with db.acquire() as con:
        async with con.transaction():
            u = await con.fetchrow("select * from users where id=$1 for update", uid)
            if not u:
                return web.json_response({"ok": False, "error": "Пользователь не найден"})

            if case_id == "free":
                if not u["sub_main"]:
                    return web.json_response({
                        "ok": False,
                        "error": f"Сначала подпишись на {REQUIRED_CHANNEL} во вкладке «Задания»!"
                    })
                if u["last_free_case"] + 86400 > now_ts:
                    return web.json_response({"ok": False, "error": "Бесплатный кейс ещё перезаряжается"})
                await con.execute("update users set last_free_case=$1 where id=$2", now_ts, uid)
            else:
                cost = cfg["cost"]
                if u["avail"] < cost:
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд на балансе"})
                await con.execute("update users set avail = avail - $1 where id=$2", cost, uid)
                await log(con, uid, -cost, f"Открытие кейса: {cfg['title']}")

            rewards = cfg["rewards"]
            weights = [r["weight"] for r in rewards]
            win = random.choices(rewards, weights=weights, k=1)[0]

            req_id = None
            if win["type"] == "stars" and win["value"] > 0:
                await con.execute(
                    "update users set avail = avail + $1 where id=$2", win["value"], uid
                )
                await log(con, uid, win["value"], f"Выигрыш из кейса ({cfg['title']}): {win['label']}")
            elif win["type"] == "gift":
                req_id = await con.fetchval(
                    "insert into requests(user_id, kind, item, title, price) "
                    "values($1, 'case_gift', $2, $3, 0) returning id",
                    uid, case_id, win["value"]
                )
                await log(con, uid, 0, f"Дроп подарка из кейса: {win['value']} (#{req_id})")

            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    if win["type"] == "gift" and req_id:
        try:
            uname = f"@{tg_user.get('username')}" if tg_user.get("username") else f"ID {uid}"
            await bot_instance.send_message(
                ADMIN_ID,
                f"🎉 **Дроп из кейса #{req_id}!**
"
                f"Игрок: {uname} (`{uid}`)
"
                f"Приз: **{win['value']}**",
                parse_mode="Markdown",
            )
        except Exception:
            pass

    return web.json_response({
        "ok": True,
        "reward": win,
        "reqId": req_id,
        "avail": new_avail,
        "allRewards": [r["label"] for r in rewards],
    })


async def api_upgrade(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    bet = int(body.get("bet", 0))
    mult = float(body.get("mult", 2.0))

    if bet < 1 or mult not in (1.5, 2.0, 3.0, 5.0, 10.0):
        return web.json_response({"ok": False, "error": "Неверные параметры ставки"})

    win_chance = round(88.0 / mult, 2)
    roll = random.uniform(0, 100)
    is_win = roll <= win_chance
    prize = int(round(bet * mult)) if is_win else 0

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1 where id=$2 and avail >= $1",
                bet, uid
            )
            if res == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд на балансе"})

            if is_win:
                await con.execute(
                    "update users set avail = avail + $1 where id=$2", prize, uid
                )
                await log(con, uid, prize - bet, f"Апгрейд x{mult} ПОБЕДА (+{prize} ⭐)")
            else:
                await log(con, uid, -bet, f"Апгрейд x{mult} проигрыш (-{bet} ⭐)")

            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    return web.json_response({
        "ok": True,
        "win": is_win,
        "chance": win_chance,
        "roll": round(roll, 2),
        "prize": prize,
        "avail": new_avail,
    })


async def api_cups(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    bet = int(body.get("bet", 1))
    pick = int(body.get("pick", 1))
    if bet not in (1, 2, 5, 10) or pick not in (1, 2, 3, 4):
        return web.json_response({"ok": False, "error": "Неверный выбор"})

    win_cup = random.randint(1, 4)
    is_win = (pick == win_cup)
    prize = bet * 2 if is_win else 0

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1 where id=$2 and avail >= $1",
                bet, uid
            )
            if res == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд"})

            if is_win:
                await con.execute(
                    "update users set avail = avail + $1 where id=$2", prize, uid
                )
                await log(con, uid, bet, f"Стаканчики ПОБЕДА (+{prize} ⭐)")
            else:
                await log(con, uid, -bet, f"Стаканчики проигрыш (-{bet} ⭐)")

            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    return web.json_response({
        "ok": True,
        "win": is_win,
        "winCup": win_cup,
        "prize": prize,
        "avail": new_avail,
    })


async def api_arena_join(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    fname = tg_user.get("first_name", "Игрок")
    bet = int(body.get("bet", 2))
    if bet not in arena_rooms:
        return web.json_response({"ok": False, "error": "Неверная комната"})

    room = arena_rooms[bet]
    if uid in room["players"]:
        return web.json_response({"ok": False, "error": "Вы уже в этой комнате!"})

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1, arena = arena + $1 "
                "where id=$2 and avail >= $1",
                bet, uid
            )
            if res == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд на балансе"})
            await log(con, uid, -bet, f"Вход на PvP Арену ({bet} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    room["players"][uid] = fname
    if len(room["players"]) == 2 and room["end_ts"] == 0:
        room["end_ts"] = int(time.time()) + ARENA_WAIT
        task = asyncio.create_task(run_arena_room(bet))
        background.add(task)
        task.add_done_callback(background.discard)

    return web.json_response({
        "ok": True,
        "avail": new_avail,
        "count": len(room["players"]),
        "timeLeft": max(0, room["end_ts"] - int(time.time())) if room["end_ts"] else 0,
    })


async def api_check_task(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    task_id = str(body.get("taskId", ""))

    if task_id == "main":
        ok_sub = await is_member(bot_instance, REQUIRED_CHANNEL, uid)
        if not ok_sub:
            return web.json_response({
                "ok": False,
                "error": f"Подписка на {REQUIRED_CHANNEL} не найдена! Подпишись и нажми «Проверить»."
            })
        async with db.acquire() as con:
            async with con.transaction():
                res = await con.execute(
                    "update users set sub_main=true, avail=avail+$1 where id=$2 and sub_main=false",
                    REWARD, uid
                )
                if res == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Награда уже получена"})
                await log(con, uid, REWARD, f"Подписка на {REQUIRED_CHANNEL} (+{REWARD} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "reward": REWARD, "avail": new_avail})

    if not task_id.isdigit():
        return web.json_response({"ok": False, "error": "Неверное задание"})

    tid = int(task_id)
    task_row = await db.fetchrow("select * from tasks where id=$1 and active=true", tid)
    if not task_row or task_row["left_count"] <= 0:
        return web.json_response({"ok": False, "error": "Задание уже закончилось"})

    ok_sub = await is_member(bot_instance, task_row["chat"], uid)
    if not ok_sub:
        return web.json_response({"ok": False, "error": "Вы не подписались на канал!"})

    async with db.acquire() as con:
        async with con.transaction():
            ins = await con.fetchval(
                "insert into completions(task_id, user_id) values($1, $2) "
                "on conflict do nothing returning task_id",
                tid, uid
            )
            if not ins:
                return web.json_response({"ok": False, "error": "Уже выполнено"})
            await con.execute(
                "update tasks set left_count = left_count - 1 where id=$1", tid
            )
            await con.execute(
                "update users set avail = avail + $1 where id=$2", REWARD, uid
            )
            await log(con, uid, REWARD, f"Задание #{tid} (+{REWARD} ⭐)")

            u = await con.fetchrow("select ref_by, ref_paid from users where id=$1", uid)
            if u and u["ref_by"] and not u["ref_paid"]:
                done_cnt = await con.fetchval(
                    "select count(*) from completions where user_id=$1", uid
                )
                if done_cnt >= REF_TASKS:
                    await con.execute("update users set ref_paid=true where id=$1", uid)
                    await con.execute(
                        "update users set avail=avail+$1 where id=$2", REF_BONUS, u["ref_by"]
                    )
                    await log(con, u["ref_by"], REF_BONUS, f"Бонус за друга #{uid}")

            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    return web.json_response({"ok": True, "reward": REWARD, "avail": new_avail})


async def api_invoice(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    stars = int(body.get("stars", 10))
    if stars < 1 or stars > 10000:
        return web.json_response({"ok": False, "error": "Сумма от 1 до 10000 ⭐"})

    link = await bot_instance.create_invoice_link(
        title=f"Пополнение на {stars} ⭐",
        description=f"Зачисление {stars} ⭐ на баланс в StarUp",
        payload=f"topup:{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} ⭐", amount=stars)],
    )
    return web.json_response({"ok": True, "invoiceUrl": link})


async def api_withdraw(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)

    uid = int(tg_user["id"])
    key = body.get("itemKey")
    item = WITHDRAW_ITEMS.get(key)
    if not item:
        return web.json_response({"ok": False, "error": "Подарок не найден"})

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1 where id=$2 and avail >= $1",
                item["price"], uid
            )
            if res == "UPDATE 0":
                return web.json_response({"ok": False, "error": "Недостаточно звёзд на балансе"})
            req_id = await con.fetchval(
                "insert into requests(user_id, kind, item, title, price) "
                "values($1, 'gift', $2, $3, $4) returning id",
                uid, key, item["title"], item["price"]
            )
            await log(con, uid, -item["price"], f"Вывод подарка: {item['title']} (#{req_id})")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    try:
        uname = f"@{tg_user.get('username')}" if tg_user.get("username") else f"ID {uid}"
        await bot_instance.send_message(
            ADMIN_ID,
            f"🎁 **Заявка на вывод #{req_id} (из Mini App)**
"
            f"Игрок: {uname} (`{uid}`)
"
            f"Приз: **{item['title']}** ({item['price']} ⭐)",
            parse_mode="Markdown",
        )
    except Exception:
        pass

    return web.json_response({
        "ok": True,
        "reqId": req_id,
        "title": item["title"],
        "avail": new_avail,
        "support": SUPPORT_USER,
    })


# ---------- Запуск сервера ----------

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
    await bot.delete_webhook()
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
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/cups", api_cups)
    app.router.add_post("/api/arena_join", api_arena_join)
    app.router.add_post("/api/check_task", api_check_task)
    app.router.add_post("/api/invoice", api_invoice)
    app.router.add_post("/api/withdraw", api_withdraw)

    SimpleRequestHandler(dispatcher=dp, bot=bot_instance, secret_token=SECRET).register(app, path="/webhook")
    setup_application(app, dp, bot=bot_instance)

    port = int(os.getenv("PORT", "8080"))
    web.run_app(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
