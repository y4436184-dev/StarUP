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

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["BOT_TOKEN"]
DB_URL = os.environ["DATABASE_URL"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
SECRET = os.environ["WEBHOOK_SECRET"]
SUPPORT_USER = "@cohoctb"

# Твой TON-кошелек и актуальный курс (1 TON ~ $0.725 -> ~50 Stars)
TON_WALLET = "UQB4xF12yyVYKw9RWE8fNdle24Mdb9Ex7GjS3gVP_VPgM3KC"
TON_TO_STARS = int(os.getenv("TON_TO_STARS", "50"))

# Экономика заданий и рефералов
PRICE = 3          # цена подписчика для заказчика
REWARD = 2         # награда исполнителю
REF_WELCOME = 1    # бонус новичку по рефке
REF_BONUS = 2      # награда пригласившему
REF_TASKS = 2      # после скольких заданий друга
HOLD_DAYS = 3      # холд награды (дни)

# Игры
ARENA_WAIT = 60
ARENA_ROOMS = {2: "Новичок (2 ⭐)", 5: "Профи (5 ⭐)", 10: "VIP (10 ⭐)"}
CUPS_STAKES = [1, 5, 10]

# Кейсы для Mini App
CASES = {
    "free": {
        "name": "Бесплатный кейс (24ч)",
        "price": 0,
        "free_daily": True,
        "rewards": [
            {"type": "stars", "val": 1, "label": "1 ⭐", "weight": 55.0},
            {"type": "stars", "val": 2, "label": "2 ⭐", "weight": 25.0},
            {"type": "stars", "val": 3, "label": "3 ⭐", "weight": 12.0},
            {"type": "stars", "val": 4, "label": "4 ⭐", "weight": 5.0},
            {"type": "stars", "val": 5, "label": "5 ⭐", "weight": 2.5},
            {"type": "gift", "val": 0, "label": "🧸 Мишка Telegram", "weight": 0.5},
        ],
    },
    "bronze": {
        "name": "Бронзовый кейс",
        "price": 5,
        "free_daily": False,
        "rewards": [
            {"type": "stars", "val": 2, "label": "2 ⭐", "weight": 50.0},
            {"type": "stars", "val": 4, "label": "4 ⭐", "weight": 30.0},
            {"type": "stars", "val": 8, "label": "8 ⭐", "weight": 14.0},
            {"type": "stars", "val": 15, "label": "15 ⭐", "weight": 5.0},
            {"type": "gift", "val": 0, "label": "🧸 Мишка Telegram", "weight": 1.0},
        ],
    },
    "gold": {
        "name": "Золотой кейс",
        "price": 15,
        "free_daily": False,
        "rewards": [
            {"type": "stars", "val": 5, "label": "5 ⭐", "weight": 45.0},
            {"type": "stars", "val": 12, "label": "12 ⭐", "weight": 30.0},
            {"type": "stars", "val": 25, "label": "25 ⭐", "weight": 17.0},
            {"type": "stars", "val": 50, "label": "50 ⭐", "weight": 6.0},
            {"type": "gift", "val": 0, "label": "🎁 Редкий подарок", "weight": 2.0},
        ],
    },
}

GIFTS_CATALOG = {
    "bear": ("🧸 Мишка Telegram", 25),
    "heart": ("💝 Сердце Telegram", 25),
    "rose": ("🌹 Роза Telegram", 50),
    "cake": ("🎂 Торт Telegram", 100),
}

SCHEMA = """
create table if not exists users(
  id bigint primary key,
  username text,
  avail int not null default 0,
  pending int not null default 0,
  ref_by bigint,
  ref_paid bool not null default false,
  banned bool not null default false,
  tries int not null default 0,
  arena int not null default 0,
  arena_room int not null default 0,
  last_case timestamptz,
  created timestamptz not null default now()
);
create table if not exists tasks(
  id serial primary key,
  owner_id bigint,
  chat text not null,
  total int not null,
  left_count int not null,
  active bool not null default true
);
create table if not exists completions(
  task_id int,
  user_id bigint,
  status text not null default 'pending',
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
create table if not exists nfts(
  id serial primary key,
  title text,
  photo text,
  price int,
  active bool not null default true
);
create table if not exists requests(
  id serial primary key,
  user_id bigint,
  kind text,
  item text,
  title text,
  price int,
  cost int not null default 0,
  status text not null default 'new'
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
drafts: dict[int, dict] = {}
arena_lobbies: dict[int, set[int]] = {2: set(), 5: set(), 10: set()}
arena_tasks: dict[int, asyncio.Task] = {}
background: set[asyncio.Task] = set()


def kb(*rows):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t, web_app=WebAppInfo(url=d[4:]))
                if d.startswith("app:")
                else InlineKeyboardButton(text=t, url=d[4:])
                if d.startswith("url:")
                else InlineKeyboardButton(text=t, callback_data=d)
                for t, d in row
            ]
            for row in rows
        ]
    )


def main_menu():
    return kb(
        [("🚀 Открыть Mini App (Кейсы и Задания)", f"app:{BASE_URL}/app")],
        [("📋 Задания", "tasks"), ("👤 Профиль", "profile")],
        [("🥤 Стаканчики", "cups"), ("⚔️ PvP Арена", "arena")],
        [("🎁 Магазин", "gifts"), ("🖼 NFT", "nfts")],
        [("👥 Друзья (+2 ⭐)", "ref"), ("📢 Реклама канала", "order")],
    )


async def is_member(bot: Bot, chat: str, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat, user_id)
        return m.status in ("member", "administrator", "creator") or (
            m.status == "restricted" and m.is_member
        )
    except Exception:
        return False


async def log(con, user_id: int, amount: int, reason: str):
    await con.execute(
        "insert into history(user_id, amount, reason) values($1, $2, $3)",
        user_id,
        amount,
        reason,
    )


class Guard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        paid = isinstance(event, Message) and event.successful_payment
        if user and not paid and await db.fetchval(
            "select banned from users where id=$1", user.id
        ):
            return
        return await handler(event, data)


def verify_webapp_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        return None
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc_hash, received_hash):
        return None
    try:
        return json.loads(parsed.get("user", "{}"))
    except Exception:
        return None


# ---------- Основные команды бота ----------


@router.message(CommandStart())
async def start(m: Message, command: CommandObject, bot: Bot):
    uid = m.from_user.id
    uname = m.from_user.username
    exists = await db.fetchval("select id from users where id=$1", uid)
    ref = None
    arg = command.args or ""
    if not exists and arg.startswith("ref") and arg[3:].isdigit():
        cand = int(arg[3:])
        if cand != uid and await db.fetchval("select id from users where id=$1", cand):
            ref = cand

    welcome_bonus = REF_WELCOME if ref else 0
    async with db.acquire() as con:
        async with con.transaction():
            await con.execute(
                "insert into users(id, username, avail, ref_by) values($1, $2, $3, $4) "
                "on conflict(id) do update set username=excluded.username",
                uid,
                uname,
                welcome_bonus,
                ref,
            )
            if welcome_bonus > 0:
                await log(con, uid, welcome_bonus, "Приветственный бонус по реферальной ссылке")

    if ref:
        try:
            await bot.send_message(
                ref,
                f"👥 По вашей ссылке зарегистрировался новый друг! "
                f"Вы получите +{REF_BONUS} ⭐, когда он выполнит {REF_TASKS} задания.",
            )
        except Exception:
            pass

    bonus_note = f"\n🎁 Вам начислен стартовый бонус: +{welcome_bonus} ⭐!" if welcome_bonus else ""
    await m.answer(
        f"⭐ **StarUp** — открывай кейсы, выполняй задания и побеждай на PvP-арене!{bonus_note}\n\n"
        f"Нажми **«Открыть Mini App»**, чтобы крутить рулетку кейсов и пополнить баланс.",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "menu")
async def back_menu(c: CallbackQuery):
    await c.message.answer("Главное меню:", reply_markup=main_menu())
    await c.answer()


@router.callback_query(F.data == "profile")
async def profile(c: CallbackQuery):
    u = await db.fetchrow("select * from users where id=$1", c.from_user.id)
    if not u:
        return await c.answer("Сначала нажми /start", show_alert=True)
    await c.message.answer(
        f"👤 **Профиль**\n"
        f"ID: `{u['id']}`\n"
        f"Доступно: **{u['avail']} ⭐**\n"
        f"В ожидании (холд {HOLD_DAYS} дн.): **{u['pending']} ⭐**\n"
        f"Сыграно игр: {u['tries']}\n\n"
        f"Выдача подарков: {SUPPORT_USER}",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data == "ref")
async def referral(c: CallbackQuery, bot: Bot):
    me = await bot.me()
    uid = c.from_user.id
    count = await db.fetchval("select count(*) from users where ref_by=$1", uid)
    earned = (
        await db.fetchval(
            "select coalesce(sum(amount), 0) from history where user_id=$1 and reason like 'Реферал%'",
            uid,
        )
        or 0
    )
    link = f"https://t.me/{me.username}?start=ref{uid}"
    share_url = f"https://t.me/share/url?url={link}&text=Забирай бесплатный кейс и звёзды в StarUp!"
    await c.message.answer(
        f"👥 **Партнёрская программа**\n\n"
        f"🔗 Ваша ссылка:\n`{link}`\n\n"
        f"• Друг получает **+{REF_WELCOME} ⭐** сразу при входе\n"
        f"• Вы получаете **+{REF_BONUS} ⭐**, когда друг выполнит {REF_TASKS} задания\n\n"
        f"Приглашено друзей: **{count}**\n"
        f"Заработано: **{earned} ⭐**",
        reply_markup=kb([("📤 Отправить друзьям", f"url:{share_url}")], [("🔙 В меню", "menu")]),
        parse_mode="Markdown",
    )
    await c.answer()


# ---------- Стаканчики (реальные Telegram Stars) ----------


@router.callback_query(F.data == "cups")
async def cups_menu(c: CallbackQuery):
    await c.message.answer(
        "🥤 **Игра «Стаканчики»**\n\n"
        "4 стакана — под одним спрятан приз **x2**!\n"
        "Оплата входа напрямую в Telegram Stars (⭐), выигрыш сразу на ваш баланс.\n\n"
        "Выберите размер ставки:",
        reply_markup=kb(
            [("1 ⭐ → 2 ⭐", "cups_stake:1"), ("5 ⭐ → 10 ⭐", "cups_stake:5")],
            [("10 ⭐ → 20 ⭐", "cups_stake:10")],
            [("🔙 В меню", "menu")],
        ),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("cups_stake:"))
async def cups_choose(c: CallbackQuery):
    stake = int(c.data.split(":")[1])
    if stake not in CUPS_STAKES:
        return await c.answer("Неверная ставка", show_alert=True)
    await c.message.answer(
        f"Ставка: **{stake} ⭐** (выигрыш **{stake * 2} ⭐**). Выберите стакан:",
        reply_markup=kb(
            [
                ("🥤 1", f"cup_pay:{stake}:1"),
                ("🥤 2", f"cup_pay:{stake}:2"),
                ("🥤 3", f"cup_pay:{stake}:3"),
                ("🥤 4", f"cup_pay:{stake}:4"),
            ],
            [("🔙 Назад", "cups")],
        ),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("cup_pay:"))
async def cups_invoice(c: CallbackQuery):
    _, stake_s, cup_s = c.data.split(":")
    stake = int(stake_s)
    await c.message.answer_invoice(
        title=f"Стаканчики ({stake} ⭐)",
        description=f"Стакан №{cup_s}. При победе вы получите {stake * 2} ⭐ на баланс!",
        payload=f"cups:{stake}:{cup_s}",
        currency="XTR",
        prices=[LabeledPrice(label=f"Ставка {stake} ⭐", amount=stake)],
    )
    await c.answer()


# ---------- PvP Арена (с комиссией бота) ----------


@router.callback_query(F.data == "arena")
async def arena_menu(c: CallbackQuery):
    u = await db.fetchrow("select avail, arena, arena_room from users where id=$1", c.from_user.id)
    if not u:
        return await c.answer("Нажмите /start", show_alert=True)
    lines = [
        f"• {name}: **{len(arena_lobbies[bet])} чел.**"
        for bet, name in ARENA_ROOMS.items()
    ]
    status = f"Вы в комнате на {u['arena_room']} ⭐" if u["arena"] > 0 else "Вы не в бою"
    await c.message.answer(
        "⚔️ **PvP Арена**\n\n"
        + "\n".join(lines)
        + f"\n\nСтатус: {status}\n"
        f"Победитель забирает 90% банка (минимум 1 ⭐ комиссия арены). Таймер: {ARENA_WAIT} сек.",
        reply_markup=kb(
            [("⚔️ Войти 2 ⭐", "arena_join:2"), ("⚔️ Войти 5 ⭐", "arena_join:5")],
            [("⚔️ Войти 10 ⭐", "arena_join:10")],
            [("🔙 В меню", "menu")],
        ),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("arena_join:"))
async def arena_join(c: CallbackQuery, bot: Bot):
    bet = int(c.data.split(":")[1])
    if bet not in ARENA_ROOMS:
        return await c.answer("Комната не найдена", show_alert=True)
    uid = c.from_user.id
    if any(uid in lobby for lobby in arena_lobbies.values()):
        return await c.answer("Вы уже участвуете в раунде!", show_alert=True)

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1, arena = $1, arena_room = $1, tries = tries + 1 "
                "where id = $2 and avail >= $1 and arena = 0",
                bet,
                uid,
            )
            if res == "UPDATE 0":
                return await c.answer("Недостаточно звёзд на балансе!", show_alert=True)
            await log(con, uid, -bet, f"Вход на PvP Арену ({bet} ⭐)")

    arena_lobbies[bet].add(uid)
    await c.answer(f"Вы вошли в комнату {bet} ⭐!")
    await c.message.answer(
        f"✅ Ставка **{bet} ⭐** принята! Игроков в комнате: **{len(arena_lobbies[bet])}**.",
        parse_mode="Markdown",
    )

    if len(arena_lobbies[bet]) >= 2 and bet not in arena_tasks:
        task = asyncio.create_task(run_arena(bot, bet))
        arena_tasks[bet] = task
        background.add(task)
        task.add_done_callback(lambda t: (background.discard(t), arena_tasks.pop(bet, None)))


async def run_arena(bot: Bot, bet: int):
    await asyncio.sleep(ARENA_WAIT)
    players_list = list(arena_lobbies[bet])
    arena_lobbies[bet].clear()

    if len(players_list) < 2:
        for uid in players_list:
            async with db.acquire() as con:
                await con.execute(
                    "update users set avail = avail + arena, arena = 0, arena_room = 0 where id = $1",
                    uid,
                )
        return

    winner_id = random.choice(players_list)
    total_bank = len(players_list) * bet
    fee = max(1, int(total_bank * 0.1))
    prize = total_bank - fee

    async with db.acquire() as con:
        async with con.transaction():
            await con.execute(
                "update users set arena = 0, arena_room = 0 where id = any($1::bigint[])",
                players_list,
            )
            await con.execute(
                "update users set avail = avail + $1 where id = $2", prize, winner_id
            )
            await log(con, winner_id, prize, f"Победа на PvP Арене (банк {total_bank} ⭐)")

    for uid in players_list:
        try:
            if uid == winner_id:
                await bot.send_message(uid, f"🏆 **Победа на Арене!** Вы выиграли **{prize} ⭐**!", parse_mode="Markdown")
            else:
                await bot.send_message(uid, f"😔 Вы проиграли на Арене. Победитель забрал **{prize} ⭐**.", parse_mode="Markdown")
        except Exception:
            pass


# ---------- Задания и Реклама ----------


@router.callback_query(F.data == "tasks")
async def list_tasks(c: CallbackQuery):
    uid = c.from_user.id
    rows = await db.fetch(
        "select id, chat from tasks t where active=true and left_count > 0 "
        "and not exists(select 1 from completions where task_id=t.id and user_id=$1) limit 10",
        uid,
    )
    if not rows:
        await c.message.answer("Сейчас нет доступных заданий. Загляните позже!", reply_markup=main_menu())
        return await c.answer()

    buttons = [[(f"📢 Подписаться на {r['chat']} (+{REWARD} ⭐)", f"do_task:{r['id']}")] for r in rows]
    buttons.append([("🔙 В меню", "menu")])
    await c.message.answer(
        f"📋 **Доступные задания**\nНаграда за подписку: **{REWARD} ⭐** (зачисляется после {HOLD_DAYS} дн. проверки):",
        reply_markup=kb(*buttons),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("do_task:"))
async def task_detail(c: CallbackQuery):
    tid = int(c.data.split(":")[1])
    t = await db.fetchrow("select * from tasks where id=$1 and active=true", tid)
    if not t:
        return await c.answer("Задание уже завершено", show_alert=True)
    uname = t["chat"].lstrip("@")
    await c.message.answer(
        f"1. Подпишитесь на канал {t['chat']}\n"
        f"2. Нажмите «Проверить подписку»\n"
        f"⚠️ Не отписывайтесь {HOLD_DAYS} дня, иначе награда сгорит.",
        reply_markup=kb(
            [("➡️ Перейти в канал", f"url:https://t.me/{uname}")],
            [("✅ Проверить подписку", f"check_task:{tid}")],
            [("🔙 К заданиям", "tasks")],
        ),
    )
    await c.answer()


@router.callback_query(F.data.startswith("check_task:"))
async def check_task(c: CallbackQuery, bot: Bot):
    tid = int(c.data.split(":")[1])
    uid = c.from_user.id
    t = await db.fetchrow("select * from tasks where id=$1 and active=true and left_count > 0", tid)
    if not t:
        return await c.answer("Задание недоступно", show_alert=True)
    if not await is_member(bot, t["chat"], uid):
        return await c.answer("Вы еще не подписались на канал!", show_alert=True)

    async with db.acquire() as con:
        async with con.transaction():
            ins = await con.fetchval(
                "insert into completions(task_id, user_id) values($1, $2) on conflict do nothing returning task_id",
                tid,
                uid,
            )
            if not ins:
                return await c.answer("Вы уже выполнили это задание!", show_alert=True)
            await con.execute(
                "update tasks set left_count = left_count - 1, active = (left_count - 1 > 0) where id=$1",
                tid,
            )
            await con.execute("update users set pending = pending + $1 where id=$2", REWARD, uid)
            await log(con, uid, REWARD, f"Задание #{tid} (в ожидании)")

            # Проверка реферального бонуса
            u = await con.fetchrow("select ref_by, ref_paid from users where id=$1", uid)
            if u and u["ref_by"] and not u["ref_paid"]:
                done_cnt = await con.fetchval("select count(*) from completions where user_id=$1", uid)
                if done_cnt >= REF_TASKS:
                    await con.execute("update users set ref_paid = true where id=$1", uid)
                    await con.execute("update users set avail = avail + $1 where id=$2", REF_BONUS, u["ref_by"])
                    await log(con, u["ref_by"], REF_BONUS, f"Реферал {uid} выполнил {REF_TASKS} задания")
                    try:
                        await bot.send_message(u["ref_by"], f"🎉 Ваш друг выполнил задания! Начислено **+{REF_BONUS} ⭐**.", parse_mode="Markdown")
                    except Exception:
                        pass

    await c.answer(f"+{REWARD} ⭐ добавлено в ожидание!", show_alert=True)
    await c.message.answer(f"✅ Задание засчитано! **{REWARD} ⭐** поступят на основной баланс через {HOLD_DAYS} дн.", reply_markup=main_menu(), parse_mode="Markdown")


@router.callback_query(F.data == "order")
async def order_start(c: CallbackQuery):
    drafts[c.from_user.id] = {"step": "chat"}
    await c.message.answer(
        f"📢 **Продвижение канала**\n\n"
        f"1. Добавьте этого бота в администраторы вашего канала (чтобы он мог проверять подписки).\n"
        f"2. Отправьте `@username` вашего канала в ответном сообщении.\n"
        f"Цена: **{PRICE} ⭐** за 1 подписчика.",
        parse_mode="Markdown",
    )
    await c.answer()


@router.message(F.text & ~F.text.startswith("/"))
async def handle_draft(m: Message, bot: Bot):
    uid = m.from_user.id
    if uid not in drafts:
        return
    st = drafts[uid]
    if st["step"] == "chat":
        chat = m.text.strip()
        if not chat.startswith("@"):
            return await m.answer("Укажите корректный `@username` канала (начинается с `@`).", parse_mode="Markdown")
        try:
            me = await bot.me()
            member = await bot.get_chat_member(chat, me.id)
            if member.status not in ("administrator", "creator"):
                return await m.answer("Бот не является администратором этого канала. Назначьте его админом и попробуйте снова.")
        except Exception:
            return await m.answer("Не удалось найти канал. Проверьте юзернейм и права бота.")
        st["chat"] = chat
        st["step"] = "count"
        await m.answer(f"Канал {chat} подтверждён! Сколько подписчиков нужно? (минимум 5):")
    elif st["step"] == "count":
        if not m.text.strip().isdigit() or int(m.text.strip()) < 5:
            return await m.answer("Введите целое число от 5 и выше:")
        cnt = int(m.text.strip())
        chat = st["chat"]
        del drafts[uid]
        total_stars = cnt * PRICE
        await m.answer_invoice(
            title=f"Реклама {chat}",
            description=f"{cnt} живых подписчиков по {PRICE} ⭐",
            payload=f"order:{chat}:{cnt}",
            currency="XTR",
            prices=[LabeledPrice(label=f"{cnt} подписчиков", amount=total_stars)],
        )


# ---------- Магазин подарков и NFT (ручная выдача через @cohoctb) ----------


@router.callback_query(F.data == "gifts")
async def gifts_menu(c: CallbackQuery):
    btns = [
        [(f"{title} — {price} ⭐", f"buy_gift:{code}")]
        for code, (title, price) in GIFTS_CATALOG.items()
    ]
    btns.append([("🔙 В меню", "menu")])
    await c.message.answer(
        f"🎁 **Магазин подарков**\n\n"
        f"Выберите подарок. После оформления напишите **{SUPPORT_USER}** для получения:",
        reply_markup=kb(*btns),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("buy_gift:"))
async def buy_gift(c: CallbackQuery, bot: Bot):
    code = c.data.split(":")[1]
    if code not in GIFTS_CATALOG:
        return await c.answer("Подарок не найден", show_alert=True)
    title, price = GIFTS_CATALOG[code]
    uid = c.from_user.id

    async with db.acquire() as con:
        async with con.transaction():
            res = await con.execute(
                "update users set avail = avail - $1 where id=$2 and avail >= $1", price, uid
            )
            if res == "UPDATE 0":
                return await c.answer("Недостаточно звёзд!", show_alert=True)
            req_id = await con.fetchval(
                "insert into requests(user_id, kind, item, title, price) values($1, 'gift', $2, $3, $4) returning id",
                uid,
                code,
                title,
                price,
            )
            await log(con, uid, -price, f"Покупка подарка: {title}")

    uname = f"@{c.from_user.username}" if c.from_user.username else f"ID {uid}"
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🎁 **Новая заявка #{req_id}**\nПодарок: {title} ({price} ⭐)\nПокупатель: {uname} (`{uid}`)",
            parse_mode="Markdown",
        )
    except Exception:
        pass

    await c.message.answer(
        f"✅ Заявка **#{req_id}** на **{title}** оформлена!\n\n"
        f"Чтобы получить подарок, напишите в личные сообщения: **{SUPPORT_USER}** и укажите номер заявки `#{req_id}`.",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data == "nfts")
async def nfts_menu(c: CallbackQuery):
    rows = await db.fetch("select id, title, price from nfts where active=true order by id desc")
    if not rows:
        await c.message.answer("Витрина NFT пока пуста. Загляните позже!", reply_markup=main_menu())
        return await c.answer()
    btns = [[(f"🖼 {r['title']} — {r['price']} ⭐", f"buy_nft:{r['id']}")] for r in rows]
    btns.append([("🔙 В меню", "menu")])
    await c.message.answer(
        f"🖼 **Коллекционные подарки (NFT)**\nВыдача через {SUPPORT_USER}:",
        reply_markup=kb(*btns),
        parse_mode="Markdown",
    )
    await c.answer()


@router.callback_query(F.data.startswith("buy_nft:"))
async def buy_nft(c: CallbackQuery, bot: Bot):
    nid = int(c.data.split(":")[1])
    uid = c.from_user.id
    async with db.acquire() as con:
        async with con.transaction():
            nft = await con.fetchrow("select * from nfts where id=$1 and active=true for update", nid)
            if not nft:
                return await c.answer("Лот уже выкуплен!", show_alert=True)
            res = await con.execute(
                "update users set avail = avail - $1 where id=$2 and avail >= $1", nft["price"], uid
            )
            if res == "UPDATE 0":
                return await c.answer("Недостаточно звёзд!", show_alert=True)
            await con.execute("update nfts set active=false where id=$1", nid)
            req_id = await con.fetchval(
                "insert into requests(user_id, kind, item, title, price) values($1, 'nft', $2, $3, $4) returning id",
                uid,
                str(nid),
                nft["title"],
                nft["price"],
            )
            await log(con, uid, -nft["price"], f"Покупка NFT: {nft['title']}")

    uname = f"@{c.from_user.username}" if c.from_user.username else f"ID {uid}"
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🖼 **Новая заявка NFT #{req_id}**\nЛот: {nft['title']} ({nft['price']} ⭐)\nПокупатель: {uname} (`{uid}`)",
            parse_mode="Markdown",
        )
    except Exception:
        pass

    await c.message.answer(
        f"✅ Вы купили **{nft['title']}** (Заявка **#{req_id}**)!\n\n"
        f"Напишите **{SUPPORT_USER}** для передачи подарка.",
        reply_markup=main_menu(),
        parse_mode="Markdown",
    )
    await c.answer()


@router.message(Command("addnft"))
async def admin_add_nft(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        return await m.answer("Использование: `/addnft 50 Название подарка`", parse_mode="Markdown")
    price = int(parts[1])
    title = parts[2].strip()
    nid = await db.fetchval(
        "insert into nfts(title, price) values($1, $2) returning id", title, price
    )
    await m.answer(f"✅ Лот #{nid} добавлен: **{title}** за **{price} ⭐**", parse_mode="Markdown")


# ---------- Обработка платежей Telegram Stars (XTR) ----------


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(m: Message):
    pay = m.successful_payment
    payload = pay.invoice_payload
    uid = m.from_user.id
    charge_id = pay.telegram_payment_charge_id

    async with db.acquire() as con:
        async with con.transaction():
            ins = await con.fetchval(
                "insert into payments(charge_id, user_id, stars) values($1, $2, $3) "
                "on conflict do nothing returning charge_id",
                charge_id,
                uid,
                pay.total_amount,
            )
            if not ins:
                return

            if payload.startswith("topup:"):
                stars_amt = int(payload.split(":")[1])
                await con.execute("update users set avail = avail + $1 where id=$2", stars_amt, uid)
                await log(con, uid, stars_amt, "Пополнение баланса через Telegram Stars")
                await m.answer(f"✅ Баланс пополнен на **{stars_amt} ⭐**!", reply_markup=main_menu(), parse_mode="Markdown")

            elif payload.startswith("cups:"):
                _, stake_s, cup_s = payload.split(":")
                stake = int(stake_s)
                choice = int(cup_s)
                win_cup = random.randint(1, 4)
                await con.execute("update users set tries = tries + 1 where id=$1", uid)
                if choice == win_cup:
                    prize = stake * 2
                    await con.execute("update users set avail = avail + $1 where id=$2", prize, uid)
                    await log(con, uid, prize, f"Победа в Стаканчиках (№{win_cup})")
                    await m.answer(
                        f"🎉 **Победа!** Приз был под стаканом **№{win_cup}**.\nНачислено **+{prize} ⭐**!",
                        reply_markup=main_menu(),
                        parse_mode="Markdown",
                    )
                else:
                    await log(con, uid, 0, f"Проигрыш в Стаканчиках (выбран №{choice}, выпал №{win_cup})")
                    await m.answer(
                        f"😔 **Мимо!** Вы выбрали №{choice}, а приз был под стаканом **№{win_cup}**.",
                        reply_markup=main_menu(),
                        parse_mode="Markdown",
                    )

            elif payload.startswith("order:"):
                _, chat, cnt_s = payload.split(":")
                cnt = int(cnt_s)
                tid = await con.fetchval(
                    "insert into tasks(owner_id, chat, total, left_count) values($1, $2, $3, $3) returning id",
                    uid,
                    chat,
                    cnt,
                )
                await log(con, uid, 0, f"Заказ рекламы {chat} ({cnt} подп.)")
                await m.answer(
                    f"📢 Рекламная кампания **#{tid}** для {chat} ({cnt} подписчиков) запущена!",
                    reply_markup=main_menu(),
                    parse_mode="Markdown",
                )


# ---------- Фоновые воркеры (Холд заданий + Автопроверка TON) ----------


async def hold_worker(bot: Bot):
    while True:
        await asyncio.sleep(3600)
        try:
            rows = await db.fetch(
                "select c.task_id, c.user_id, t.chat from completions c "
                "join tasks t on t.id = c.task_id "
                f"where c.status = 'pending' and c.created <= now() - interval '{HOLD_DAYS} days'"
            )
            for r in rows:
                ok = await is_member(bot, r["chat"], r["user_id"])
                async with db.acquire() as con:
                    async with con.transaction():
                        if ok:
                            await con.execute(
                                "update completions set status='approved' where task_id=$1 and user_id=$2",
                                r["task_id"],
                                r["user_id"],
                            )
                            await con.execute(
                                "update users set pending = greatest(0, pending - $1), avail = avail + $1 where id=$2",
                                REWARD,
                                r["user_id"],
                            )
                            await log(con, r["user_id"], REWARD, f"Разморозка награды за задание #{r['task_id']}")
                        else:
                            await con.execute(
                                "update completions set status='rejected' where task_id=$1 and user_id=$2",
                                r["task_id"],
                                r["user_id"],
                            )
                            await con.execute(
                                "update users set pending = greatest(0, pending - $1) where id=$2",
                                REWARD,
                                r["user_id"],
                            )
                            await log(con, r["user_id"], 0, f"Отписка от {r['chat']} — награда сгорела")
        except Exception as e:
            logging.error(f"Hold worker error: {e}")


async def ton_watcher(bot: Bot):
    url = f"https://toncenter.com/api/v2/getTransactions?address={TON_WALLET}&limit=25"
    async with aiohttp.ClientSession() as session:
        while True:
            await asyncio.sleep(20)
            try:
                async with session.get(url, timeout=10) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                for tx in data.get("result", []):
                    tx_hash = tx.get("transaction_id", {}).get("hash")
                    in_msg = tx.get("in_msg", {})
                    val_nano = int(in_msg.get("value", 0))
                    msg_text = (in_msg.get("message") or "").strip()
                    if not tx_hash or val_nano <= 0 or not msg_text.startswith("star"):
                        continue
                    uid_str = msg_text[4:]
                    if not uid_str.isdigit():
                        continue
                    uid = int(uid_str)
                    ton_amount = val_nano / 1e9
                    stars_credit = max(1, int(round(ton_amount * TON_TO_STARS)))

                    async with db.acquire() as con:
                        async with con.transaction():
                            user_ok = await con.fetchval("select id from users where id=$1", uid)
                            if not user_ok:
                                continue
                            ins = await con.fetchval(
                                "insert into payments(charge_id, user_id, stars) values($1, $2, $3) "
                                "on conflict do nothing returning charge_id",
                                f"ton:{tx_hash}",
                                uid,
                                stars_credit,
                            )
                            if not ins:
                                continue
                            await con.execute(
                                "update users set avail = avail + $1 where id=$2", stars_credit, uid
                            )
                            await log(con, uid, stars_credit, f"Пополнение TON ({ton_amount:.3f} TON)")

                    try:
                        await bot.send_message(
                            uid,
                            f"💎 Поступил перевод **{ton_amount:.3f} TON**!\nНа ваш баланс начислено **+{stars_credit} ⭐**.",
                            parse_mode="Markdown",
                        )
                    except Exception:
                        pass
            except Exception as e:
                logging.error(f"TON watcher error: {e}")


# ---------- API для Mini App (index.html) ----------


async def serve_webapp(request: web.Request):
    html_path = os.path.join(os.path.dirname(__file__), "webapp", "index.html")
    if not os.path.exists(html_path):
        return web.Response(text="webapp/index.html not found", status=404)
    return web.FileResponse(html_path)


async def api_state(request: web.Request):
    body = await request.json()
    tg_user = verify_webapp_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"error": "Invalid initData"}, status=401)
    uid = int(tg_user["id"])

    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username) values($1, $2) on conflict(id) do nothing",
            uid,
            tg_user.get("username"),
        )
        u = await con.fetchrow("select * from users where id=$1", uid)
        tasks_rows = await con.fetch(
            "select id, chat from tasks t where active=true and left_count > 0 "
            "and not exists(select 1 from completions where task_id=t.id and user_id=$1) limit 15",
            uid,
        )

    free_ready = True
    seconds_left = 0
    if u["last_case"]:
        elapsed = time.time() - u["last_case"].timestamp()
        if elapsed < 86400:
            free_ready = False
            seconds_left = int(86400 - elapsed)

    return web.json_response(
        {
            "user": {
                "id": uid,
                "avail": u["avail"],
                "pending": u["pending"],
                "free_ready": free_ready,
                "seconds_left": seconds_left,
            },
            "config": {
                "ton_wallet": TON_WALLET,
                "ton_rate": TON_TO_STARS,
                "support": SUPPORT_USER,
                "reward": REWARD,
            },
            "cases": {
                k: {
                    "name": v["name"],
                    "price": v["price"],
                    "free_daily": v["free_daily"],
                    "rewards": [r["label"] for r in v["rewards"]],
                }
                for k, v in CASES.items()
            },
            "tasks": [{"id": r["id"], "chat": r["chat"], "reward": REWARD} for r in tasks_rows],
        }
    )


async def api_open_case(request: web.Request):
    body = await request.json()
    tg_user = verify_webapp_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"error": "Invalid initData"}, status=401)
    uid = int(tg_user["id"])
    case_id = body.get("caseId")
    if case_id not in CASES:
        return web.json_response({"error": "Кейс не найден"}, status=400)

    case = CASES[case_id]
    rewards = case["rewards"]
    won = random.choices(rewards, weights=[r["weight"] for r in rewards], k=1)[0]

    async with db.acquire() as con:
        async with con.transaction():
            u = await con.fetchrow("select * from users where id=$1 for update", uid)
            if not u:
                return web.json_response({"error": "Пользователь не найден"}, status=404)

            if case["free_daily"]:
                if u["last_case"] and (time.time() - u["last_case"].timestamp()) < 86400:
                    return web.json_response({"error": "Бесплатный кейс доступен раз в 24 часа"}, status=400)
                await con.execute("update users set last_case = now(), tries = tries + 1 where id=$1", uid)
            else:
                if u["avail"] < case["price"]:
                    return web.json_response({"error": "Недостаточно звёзд на балансе"}, status=400)
                await con.execute(
                    "update users set avail = avail - $1, tries = tries + 1 where id=$2",
                    case["price"],
                    uid,
                )
                await log(con, uid, -case["price"], f"Открытие кейса: {case['name']}")

            req_id = None
            if won["type"] == "stars":
                await con.execute("update users set avail = avail + $1 where id=$2", won["val"], uid)
                await log(con, uid, won["val"], f"Выигрыш из кейса ({case['name']}): {won['label']}")
            else:
                req_id = await con.fetchval(
                    "insert into requests(user_id, kind, item, title, price) values($1, 'case_gift', $2, $3, 0) returning id",
                    uid,
                    case_id,
                    won["label"],
                )
                await log(con, uid, 0, f"Джекпот из кейса: {won['label']} (заявка #{req_id})")

            new_avail = await con.fetchval("select avail from users where id=$1", uid)

    if won["type"] == "gift":
        uname = f"@{tg_user.get('username')}" if tg_user.get("username") else f"ID {uid}"
        try:
            await bot_instance.send_message(
                ADMIN_ID,
                f"🎉 **Джекпот из кейса! Заявка #{req_id}**\nПриз: {won['label']}\nИгрок: {uname} (`{uid}`)",
                parse_mode="Markdown",
            )
        except Exception:
            pass

    return web.json_response(
        {
            "ok": True,
            "reward": won["label"],
            "type": won["type"],
            "req_id": req_id,
            "support": SUPPORT_USER,
            "avail": new_avail,
        }
    )


async def api_check_task(request: web.Request):
    body = await request.json()
    tg_user = verify_webapp_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"error": "Invalid initData"}, status=401)
    uid = int(tg_user["id"])
    tid = int(body.get("taskId", 0))

    t = await db.fetchrow("select * from tasks where id=$1 and active=true and left_count > 0", tid)
    if not t:
        return web.json_response({"error": "Задание уже завершено"}, status=400)
    if not await is_member(bot_instance, t["chat"], uid):
        return web.json_response({"error": "Вы не подписаны на канал!"}, status=400)

    async with db.acquire() as con:
        async with con.transaction():
            ins = await con.fetchval(
                "insert into completions(task_id, user_id) values($1, $2) on conflict do nothing returning task_id",
                tid,
                uid,
            )
            if not ins:
                return web.json_response({"error": "Задание уже выполнено"}, status=400)
            await con.execute(
                "update tasks set left_count = left_count - 1, active = (left_count - 1 > 0) where id=$1",
                tid,
            )
            await con.execute("update users set pending = pending + $1 where id=$2", REWARD, uid)
            await log(con, uid, REWARD, f"Задание #{tid} из Mini App")

            u = await con.fetchrow("select ref_by, ref_paid from users where id=$1", uid)
            if u and u["ref_by"] and not u["ref_paid"]:
                done_cnt = await con.fetchval("select count(*) from completions where user_id=$1", uid)
                if done_cnt >= REF_TASKS:
                    await con.execute("update users set ref_paid = true where id=$1", uid)
                    await con.execute("update users set avail = avail + $1 where id=$2", REF_BONUS, u["ref_by"])
                    await log(con, u["ref_by"], REF_BONUS, f"Реферал {uid} выполнил {REF_TASKS} задания")

        new_pending = await con.fetchval("select pending from users where id=$1", uid)

    return web.json_response({"ok": True, "reward": REWARD, "pending": new_pending})


async def api_create_stars_invoice(request: web.Request):
    body = await request.json()
    tg_user = verify_webapp_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"error": "Invalid initData"}, status=401)
    amount = int(body.get("amount", 0))
    if amount < 1 or amount > 10000:
        return web.json_response({"error": "Укажите сумму от 1 до 10000 ⭐"}, status=400)

    link = await bot_instance.create_invoice_link(
        title=f"Пополнение баланса на {amount} ⭐",
        description="Мгновенное зачисление звёзд на внутренний счёт StarUp",
        payload=f"topup:{amount}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{amount} ⭐", amount=amount)],
    )
    return web.json_response({"ok": True, "invoice_link": link})


# ---------- Запуск приложения и вебхука (Render) ----------


async def on_startup(app: web.Application):
    global db
    db = await asyncpg.create_pool(DB_URL)
    async with db.acquire() as con:
        await con.execute(SCHEMA)
        await con.execute("update users set avail = avail + arena, arena = 0, arena_room = 0 where arena > 0")

    await bot_instance.set_webhook(f"{BASE_URL}/webhook", secret_token=SECRET)
    t1 = asyncio.create_task(hold_worker(bot_instance))
    t2 = asyncio.create_task(ton_watcher(bot_instance))
    background.update({t1, t2})


async def on_shutdown(app: web.Application):
    for t in background:
        t.cancel()
    await db.close()


def main():
    global bot_instance
    bot_instance = Bot(token=TOKEN)
    dp = Dispatcher()
    dp.message.middleware(Guard())
    dp.callback_query.middleware(Guard())
    dp.include_router(router)

    app = web.Application()
    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)

    # Маршруты Mini App и API
    app.router.add_get("/app", serve_webapp)
    app.router.add_post("/api/state", api_state)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/check_task", api_check_task)
    app.router.add_post("/api/invoice", api_create_stars_invoice)

    SimpleRequestHandler(dispatcher=dp, bot=bot_instance, secret_token=SECRET).register(app, path="/webhook")
    setup_application(app, dp, bot=bot_instance)

    port = int(os.getenv("PORT", "8080"))
    web.run_app(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
