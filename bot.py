import asyncio, hashlib, hmac, json, logging, os, time
from urllib.parse import parse_qsl
import aiohttp, asyncpg
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Message, PreCheckoutQuery, WebAppInfo
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from data import CASES, COW_MODES, GIFTS, NFT_FEE, REF_BONUS, REQUIRED_CHANNEL, REWARD, SCHEMA, STAR_TO_RUB, SUPPORT_USER, TON_TO_STARS, TON_WALLET
import games

TOKEN = os.environ["BOT_TOKEN"]
DB_URL = os.environ["DATABASE_URL"]
ADMIN_ID = int(os.getenv("ADMIN_ID", "7027068118"))
BASE_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
SECRET = os.environ["WEBHOOK_SECRET"]
START_STICKER = os.getenv("START_STICKER", "")

router = Router()
db: asyncpg.Pool
bot_instance: Bot
background = set()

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
    return kb([("🚀 Открыть StarUp", f"web:{BASE_URL}/app")], [("💬 Поддержка @cohoctb", f"url:https://t.me/{SUPPORT_USER}")])

async def is_member(bot: Bot, chat: str, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat, user_id)
        return m.status in ("member", "administrator", "creator") or (m.status == "restricted" and getattr(m, "is_member", False))
    except Exception:
        return False

def verify_init_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        hash_val = parsed.pop("hash", None)
        if not hash_val:
            return None
        data_check_string = chr(10).join(f"{k}={v}" for k, v in sorted(parsed.items()))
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
    async with db.acquire() as con:
        await con.execute(
            "insert into users(id, username, first_name, ref_by) values($1, $2, $3, $4) "
            "on conflict(id) do update set username=excluded.username, first_name=excluded.first_name",
            m.from_user.id, m.from_user.username, m.from_user.first_name, ref
        )
        if is_new and ref:
            await con.execute("update users set avail = avail + $1 where id = $2", REF_BONUS, ref)
            await games.log(con, ref, REF_BONUS, f"Реферал {m.from_user.first_name} (+{REF_BONUS} ⭐)")
    if is_new:
        try:
            uname_txt = f"@{m.from_user.username}" if m.from_user.username else "без юзернейма"
            await bot_instance.send_message(ADMIN_ID, f"🆕 **Новый юзер!**\nИмя: {m.from_user.first_name} ({uname_txt})\nID: `{m.from_user.id}`", parse_mode="Markdown")
        except Exception:
            pass
    if START_STICKER:
        try:
            await m.answer_sticker(START_STICKER)
        except Exception:
            pass
    await m.answer(f"⭐ **StarUp** — кейсы x1–x5, реальные Telegram NFT, Live Краш, Коровка и квадратная PvP Арена!\nВывод: @{SUPPORT_USER}", reply_markup=main_menu(), parse_mode="Markdown")

@router.message(Command("admin"))
async def admin_panel(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    await m.answer(
        "🛠 **Админ-панель StarUp**\n• `/promo КОД НАГРАДА АКТИВАЦИИ`\n• `/give USER_ID СУММА`\n• `/addtask @канал 100 Название`\n• `/broadcast Текст`",
        reply_markup=kb([("📊 Статистика", "adm:stats"), ("🎁 Заявки на вывод", "adm:reqs")], [("🎟 Активные промо", "adm:promos")]),
        parse_mode="Markdown"
    )

@router.callback_query(F.data.startswith("adm:"))
async def admin_callbacks(q: CallbackQuery):
    if q.from_user.id != ADMIN_ID:
        return await q.answer("Нет доступа", show_alert=True)
    act = q.data.split(":", 1)[1]
    if act == "stats":
        users_cnt = await db.fetchval("select count(*) from users")
        today_cnt = await db.fetchval("select count(*) from users where created > now() - interval '24 hours'")
        total_wager = await db.fetchval("select coalesce(sum(wagered),0) from users")
        new_reqs = await db.fetchval("select count(*) from requests where status='new'")
        await q.message.answer(f"📊 **Статистика:**\n• Юзеров: **{users_cnt}** (+{today_cnt} за 24ч)\n• Оборот: **{total_wager} ⭐**\n• Новых заявок: **{new_reqs}**", parse_mode="Markdown")
    elif act == "reqs":
        rows = await db.fetch("select id, user_id, title, price, kind from requests where status='new' order by id asc limit 10")
        if not rows:
            return await q.answer("Новых заявок нет!", show_alert=True)
        for r in rows:
            await q.message.answer(f"🎁 Заявка **#{r['id']}** ({r['kind']})\nЮзер: `{r['user_id']}`\nПриз: **{r['title']}** ({r['price']} ⭐)", reply_markup=kb([("✅ Закрыть", f"adm:done_{r['id']}")]), parse_mode="Markdown")
    elif act.startswith("done_"):
        rid = int(act.split("_")[1])
        await db.execute("update requests set status='done' where id=$1", rid)
        await q.message.edit_text(f"✅ Заявка **#{rid}** закрыта!", parse_mode="Markdown")
    elif act == "promos":
        rows = await db.fetch("select code, reward, uses_left from promos where uses_left > 0")
        txt = "\n".join(f"• `{r['code']}`: +{r['reward']} ⭐ (ост. {r['uses_left']})" for r in rows) or "Пусто"
        await q.message.answer(f"🎟 **Промокоды:**\n{txt}", parse_mode="Markdown")
    await q.answer()

@router.message(Command("broadcast"))
async def admin_broadcast(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    text = (m.text or "").split(maxsplit=1)
    if len(text) < 2:
        return await m.answer("Формат: `/broadcast Текст`", parse_mode="Markdown")
    uids = await db.fetch("select id from users where banned=false")
    sent = 0
    for r in uids:
        try:
            await bot_instance.send_message(r["id"], text[1], reply_markup=main_menu())
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await m.answer(f"📢 Доставлено: **{sent}** из {len(uids)}", parse_mode="Markdown")

@router.message(Command("promo"))
async def admin_create_promo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = (m.text or "").split()
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return await m.answer("Формат: `/promo КОД НАГРАДА АКТИВАЦИИ`", parse_mode="Markdown")
    code, reward, uses = parts[1].upper().strip(), int(parts[2]), int(parts[3])
    await db.execute("insert into promos(code, reward, uses_left) values($1, $2, $3) on conflict(code) do update set reward=excluded.reward, uses_left=excluded.uses_left", code, reward, uses)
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
        await games.log(con, target_id, amount, f"Админ ({amount} ⭐)")
    await m.answer(f"✅ Юзеру `{target_id}` начислено **{amount} ⭐**", parse_mode="Markdown")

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

@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@router.message(F.successful_payment)
async def successful_payment(m: Message):
    pay = m.successful_payment
    payload, uid = pay.invoice_payload, m.from_user.id
    if payload.startswith("topup:"):
        base_stars = int(payload.split(":")[1])
        bonus = min(10, base_stars // 10)
        total_stars = base_stars + bonus
        async with db.acquire() as con:
            async with con.transaction():
                if not await con.fetchval("insert into payments(charge_id, user_id, stars) values($1, $2, $3) on conflict do nothing returning charge_id", pay.telegram_payment_charge_id, uid, total_stars):
                    return
                await con.execute("update users set avail = avail + $1 where id = $2", total_stars, uid)
                await games.log(con, uid, total_stars, f"Пополнение (+{base_stars} + бонус {bonus} ⭐)")
        await m.answer(f"✅ Пополнено на **+{total_stars} ⭐** (бонус +{bonus} ⭐)!", parse_mode="Markdown")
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
                await games.log(con, uid, 0, f"Вывод NFT ({item['title']}) #{req_id}")
        await m.answer(f"✅ Комиссия оплачена! Заявка NFT **#{req_id}** создана. Напиши @{SUPPORT_USER}!", parse_mode="Markdown")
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
                                stars_add = max(1, int(round((val_nano / 1_000_000_000) * TON_TO_STARS)))
                                async with db.acquire() as con:
                                    async with con.transaction():
                                        if not await con.fetchval("select 1 from ton_txs where tx_hash=$1", tx_hash) and await con.fetchval("select 1 from users where id=$1", uid):
                                            await con.execute("insert into ton_txs(tx_hash, user_id, ton_amount, stars) values($1, $2, $3, $4)", tx_hash, uid, val_nano / 1_000_000_000, stars_add)
                                            await con.execute("update users set avail = avail + $1 where id = $2", stars_add, uid)
                                            await games.log(con, uid, stars_add, f"TON (+{stars_add} ⭐)")
            except Exception:
                pass
            await asyncio.sleep(20)

async def serve_app(request: web.Request):
    return web.FileResponse("webapp/index.html")

async def api_state(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, uname, fname = int(tg_user["id"]), tg_user.get("username"), tg_user.get("first_name", "Игрок")
    async with db.acquire() as con:
        is_new = not await con.fetchval("select 1 from users where id=$1", uid)
        await con.execute("insert into users(id, username, first_name) values($1, $2, $3) on conflict(id) do update set username=excluded.username, first_name=excluded.first_name", uid, uname, fname)
        u = await con.fetchrow("select * from users where id=$1", uid)
        rows = await con.fetch("select t.id, t.chat, t.title from tasks t where t.active=true and t.left_count>0 and not exists(select 1 from completions c where c.task_id=t.id and c.user_id=$1)", uid)
        drop_rows = await con.fetch("select id, user_name, prize, source from drops where created > now() - interval '24 hours' order by id desc limit 10")
        inv_rows = await con.fetch("select id, gift_key, title, price from inventory where user_id=$1 and status='active' order by id desc", uid)
        hist_rows = await con.fetch("select amount, reason from history where user_id=$1 order by id desc limit 10", uid)
        lb_rows = await con.fetch("select first_name, wagered from users where wagered > 0 order by wagered desc limit 10")
        refs_count = await con.fetchval("select count(*) from users where ref_by=$1", uid)

    if is_new:
        try:
            await bot_instance.send_message(ADMIN_ID, f"🆕 **Новый юзер (WebApp)!**\nИмя: {fname} (@{uname or 'нет'})\nID: `{uid}`", parse_mode="Markdown")
        except Exception:
            pass

    now_ts = int(time.time())
    tasks_list = ([] if u["sub_main"] else [{"id": "main", "title": "Подписка на @COHOCTbKANAL", "url": "https://t.me/COHOCTbKANAL", "reward": REWARD, "required": True}])
    for r in rows:
        tasks_list.append({"id": str(r["id"]), "title": r["title"], "url": f"https://t.me/{r['chat'].lstrip('@')}", "reward": REWARD, "required": False})

    total_pot = sum(b["amount"] for b in games.pvp_pot["bets"])
    pvp_players = [{"uid": b["uid"], "name": b["name"], "amount": b["amount"], "chance": round((b["amount"] / total_pot) * 100, 1) if total_pot > 0 else 0, "color": b["color"]} for b in games.pvp_pot["bets"]]
    inv_list = [{"id": r["id"], "giftKey": r["gift_key"], "title": r["title"], "price": r["price"], "isNft": bool(GIFTS.get(r["gift_key"], {}).get("is_nft")), "icon": GIFTS.get(r["gift_key"], {}).get("icon", "🎁"), "feeXtr": NFT_FEE if GIFTS.get(r["gift_key"], {}).get("is_nft") else 0} for r in inv_rows]

    cow = games.cow_games.get(uid)
    cow_pub = {"active": True, "mode": cow["mode"], "bet": cow["bet"], "step": cow["step"], "curWin": int(round(cow["bet"] * COW_MODES[cow["mode"]]["mults"][cow["step"] - 1])) if cow["step"] > 0 else cow["bet"]} if cow else None

    cur_mult = 1.00
    if games.crash_state["status"] == "fly":
        cur_mult = round(min(games.crash_state["crash_point"], 1.0 + max(0.0, time.time() - games.crash_state["start_ts"]) * 0.22), 2)
    elif games.crash_state["status"] == "boom":
        cur_mult = games.crash_state["crash_point"]

    cases_pub = [{"id": cid, "title": c["title"], "cost": c["cost"], "currency": c["currency"], "badge": c["badge"], "theme": c["theme"], "rewards": [r["label"] for r in c["rewards"]]} for cid, c in CASES.items()]
    return web.json_response({
        "ok": True,
        "user": {"id": uid, "name": fname, "username": uname or "", "avail": int(u["avail"]), "rub": float(u["rub"]), "wagered": int(u["wagered"]), "freeLeft": max(0, (u["last_free_case"] + 86400) - now_ts), "subMain": u["sub_main"], "refsCount": int(refs_count)},
        "cases": cases_pub, "giftsCatalog": GIFTS, "inventory": inv_list,
        "history": [{"amount": h["amount"], "reason": h["reason"]} for h in hist_rows],
        "leaderboard": [{"name": (l["first_name"] or "Игрок")[:14], "wagered": int(l["wagered"])} for l in lb_rows],
        "tasks": tasks_list, "cow": cow_pub, "cowModes": COW_MODES,
        "crash": {"roundId": games.crash_state["round_id"], "status": games.crash_state["status"], "waitLeft": max(0, round(games.crash_state["end_wait"] - time.time(), 1)), "mult": cur_mult, "bets": games.crash_state["bets"], "history": games.crash_state["history"]},
        "pvp": {"roundId": games.pvp_pot["round_id"], "total": total_pot, "timeLeft": max(0, games.pvp_pot["end_ts"] - now_ts) if games.pvp_pot["end_ts"] else 0, "players": pvp_players, "lastResult": games.pvp_pot["last_result"]},
        "liveDrops": [{"id": d["id"], "user": d["user_name"], "prize": d["prize"], "source": d["source"]} for d in drop_rows],
        "tonWallet": TON_WALLET, "tonRate": TON_TO_STARS, "starToRub": STAR_TO_RUB, "support": SUPPORT_USER
    })

async def api_exchange(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, direction, amount = int(tg_user["id"]), body.get("direction", "stars_to_rub"), int(body.get("amount", 0))
    if amount < 1 or amount > 100000:
        return web.json_response({"ok": False, "error": "От 1"})
    async with db.acquire() as con:
        async with con.transaction():
            if direction == "stars_to_rub":
                rub_add = round(amount * STAR_TO_RUB, 2)
                if await con.execute("update users set avail = avail - $1, rub = rub + $2 where id=$3 and avail >= $1", amount, rub_add, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": "Мало ⭐"})
            else:
                rub_need = round(amount * STAR_TO_RUB, 2)
                if await con.execute("update users set rub = rub - $1, avail = avail + $2 where id=$3 and rub >= $1", rub_need, amount, uid) == "UPDATE 0":
                    return web.json_response({"ok": False, "error": f"Нужно {rub_need} ₽"})
            row = await con.fetchrow("select avail, rub from users where id=$1", uid)
    return web.json_response({"ok": True, "avail": int(row["avail"]), "rub": float(row["rub"])})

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
                return web.json_response({"ok": False, "error": "Недействителен"})
            if await con.fetchval("select 1 from promo_uses where code=$1 and user_id=$2", code, uid):
                return web.json_response({"ok": False, "error": "Уже активирован"})
            await con.execute("insert into promo_uses(code, user_id) values($1, $2)", code, uid)
            await con.execute("update promos set uses_left = uses_left - 1 where code=$1", code)
            await con.execute("update users set avail = avail + $1 where id=$2", promo["reward"], uid)
            await games.log(con, uid, promo["reward"], f"Промокод {code} (+{promo['reward']} ⭐)")
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": promo["reward"], "avail": int(new_avail)})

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
                return web.json_response({"ok": False, "error": "Не найдено"})
            if action == "sell":
                await con.execute("update inventory set status='sold' where id=$1", inv_id)
                await con.execute("update users set avail = avail + $1 where id=$2", item["price"], uid)
                await games.log(con, uid, item["price"], f"Продажа: {item['title']} (+{item['price']} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
                return web.json_response({"ok": True, "avail": int(new_avail), "soldPrice": item["price"]})
            elif action == "withdraw":
                if GIFTS.get(item["gift_key"], {}).get("is_nft"):
                    link = await bot_instance.create_invoice_link(title=f"Вывод {item['title']}", description=f"Комиссия {NFT_FEE} XTR", payload=f"nft_fee:{inv_id}", currency="XTR", prices=[LabeledPrice(label="NFT", amount=NFT_FEE)])
                    return web.json_response({"ok": True, "needInvoice": True, "invoiceUrl": link})
                await con.execute("update inventory set status='withdrawn' where id=$1", inv_id)
                req_id = await con.fetchval("insert into requests(user_id, kind, item, title, price) values($1, 'inv_gift', $2, $3, $4) returning id", uid, item["gift_key"], item["title"], item["price"])
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
                try:
                    await bot_instance.send_message(ADMIN_ID, f"🎁 Заявка #{req_id} от `{uid}`: **{item['title']}**", parse_mode="Markdown")
                except Exception:
                    pass
                return web.json_response({"ok": True, "needInvoice": False, "reqId": req_id, "title": item["title"], "avail": int(new_avail), "support": SUPPORT_USER})
    return web.json_response({"ok": False, "error": "Ошибка"})

async def api_direct_withdraw(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    uid, gkey = int(tg_user["id"]), body.get("giftKey", "bear")
    ginfo = GIFTS.get(gkey)
    if not ginfo:
        return web.json_response({"ok": False, "error": "Не найдено"})
    async with db.acquire() as con:
        async with con.transaction():
            if await con.execute("update users set avail = avail - $1 where id=$2 and avail >= $1", ginfo["price"], uid) == "UPDATE 0":
                return web.json_response({"ok": False, "error": f"Нужно {ginfo['price']} ⭐"})
            if ginfo["is_nft"]:
                inv_id = await con.fetchval("insert into inventory(user_id, gift_key, title, price) values($1, $2, $3, $4) returning id", uid, gkey, ginfo["title"], ginfo["price"])
                link = await bot_instance.create_invoice_link(title=f"Вывод {ginfo['title']}", description=f"Комиссия {NFT_FEE} XTR", payload=f"nft_fee:{inv_id}", currency="XTR", prices=[LabeledPrice(label="NFT", amount=NFT_FEE)])
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
                return web.json_response({"ok": True, "needInvoice": True, "invoiceUrl": link, "avail": int(new_avail)})
            req_id = await con.fetchval("insert into requests(user_id, kind, item, title, price) values($1, 'direct_gift', $2, $3, $4) returning id", uid, gkey, ginfo["title"], ginfo["price"])
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
            try:
                await bot_instance.send_message(ADMIN_ID, f"🎁 Прямой вывод #{req_id} от `{uid}`: **{ginfo['title']}**", parse_mode="Markdown")
            except Exception:
                pass
            return web.json_response({"ok": True, "needInvoice": False, "reqId": req_id, "title": ginfo["title"], "avail": int(new_avail), "support": SUPPORT_USER})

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
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response({"ok": True, "reward": REWARD, "avail": int(new_avail)})
    if not task_id.isdigit():
        return web.json_response({"ok": False, "error": "Ошибка"})
    tid = int(task_id)
    task_row = await db.fetchrow("select * from tasks where id=$1 and active=true", tid)
    if not task_row or task_row["left_count"] <= 0 or not await is_member(bot_instance, task_row["chat"], uid):
        return web.json_response({"ok": False, "error": "Не выполнено!"})
    async with db.acquire() as con:
        async with con.transaction():
            if not await con.fetchval("insert into completions(task_id, user_id) values($1, $2) on conflict do nothing returning task_id", tid, uid):
                return web.json_response({"ok": False, "error": "Уже выполнено"})
            await con.execute("update tasks set left_count = left_count - 1 where id=$1", tid)
            await con.execute("update users set avail = avail + $1 where id=$2", REWARD, uid)
            new_avail = await con.fetchval("select avail from users where id=$1", uid)
    return web.json_response({"ok": True, "reward": REWARD, "avail": int(new_avail)})

async def api_invoice(request: web.Request):
    body = await request.json()
    tg_user = verify_init_data(body.get("initData", ""))
    if not tg_user:
        return web.json_response({"ok": False, "error": "Auth error"}, status=401)
    stars = int(body.get("stars", 10))
    if stars < 1 or stars > 10000:
        return web.json_response({"ok": False, "error": "От 1 до 10000 ⭐"})
    bonus = min(10, stars // 10)
    link = await bot_instance.create_invoice_link(title=f"Пополнение {stars} ⭐ (+{bonus} ⭐)", description=f"Зачисление {stars + bonus} ⭐", payload=f"topup:{stars}", currency="XTR", prices=[LabeledPrice(label=f"{stars} ⭐", amount=stars)])
    return web.json_response({"ok": True, "invoiceUrl": link})

async def on_startup(bot: Bot):
    global db
    db = await asyncpg.create_pool(DB_URL, min_size=1, max_size=5)
    games.setup(db, verify_init_data, background)
    async with db.acquire() as con:
        await con.execute(SCHEMA)
        await con.execute("update users set avail = avail + arena, arena = 0 where arena > 0")
    await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=SECRET)
    for coro in (ton_watcher(), games.crash_loop()):
        t = asyncio.create_task(coro)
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
    app.router.add_post("/api/open_case", games.api_open_case)
    app.router.add_post("/api/cow", games.api_cow)
    app.router.add_post("/api/crash", games.api_crash)
    app.router.add_post("/api/upgrade", games.api_upgrade)
    app.router.add_post("/api/pvp_bet", games.api_pvp_bet)
    app.router.add_post("/api/exchange", api_exchange)
    app.router.add_post("/api/promo", api_promo)
    app.router.add_post("/api/inventory_action", api_inventory_action)
    app.router.add_post("/api/direct_withdraw", api_direct_withdraw)
    app.router.add_post("/api/check_task", api_check_task)
    app.router.add_post("/api/invoice", api_invoice)

    SimpleRequestHandler(dispatcher=dp, bot=bot_instance, secret_token=SECRET).register(app, path="/webhook")
    setup_application(app, dp, bot=bot_instance)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))

if __name__ == "__main__":
    main()
import asyncio
import random
import time
from aiohttp import web
from data import CASES, COW_MODES, GIFTS, REQUIRED_CHANNEL, ARENA_WAIT

cow_games: dict[int, dict] = {}
pvp_pot = {"round_id": 1, "bets": [], "end_ts": 0, "last_result": None}
PVP_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]
crash_state = {
    "round_id": 1,
    "status": "wait",
    "start_ts": 0,
    "end_wait": 0,
    "crash_point": 1.5,
    "bets": [],
    "history": [1.84, 3.12, 1.09, 6.45, 2.15],
}


async def log_tx(con, user_id: int, amount: int, reason: str):
    await con.execute(
        "insert into history(user_id, amount, reason) values($1, $2, $3)",
        user_id,
        amount,
        reason,
    )


async def add_live_drop(con, user_name: str, prize: str, source: str):
    await con.execute(
        "insert into drops(user_name, prize, source) values($1, $2, $3)",
        (user_name or "Игрок")[:16],
        prize,
        source,
    )
    await con.execute(
        "delete from drops where id not in (select id from drops order by id desc limit 10)"
    )


async def crash_loop():
    while True:
        crash_state["status"] = "wait"
        crash_state["bets"].clear()
        crash_state["end_wait"] = time.time() + 6.0
        await asyncio.sleep(6.0)

        r = random.random()
        cp = 1.00 if r < 0.08 else round(max(1.02, min(50.0, 0.90 / (1.0 - r))), 2)
        crash_state["crash_point"] = cp
        crash_state["status"] = "fly"
        crash_state["start_ts"] = time.time()

        fly_dur = min(22.0, (cp - 1.0) / 0.22)
        await asyncio.sleep(max(0.4, fly_dur))

        crash_state["status"] = "boom"
        crash_state["history"] = ([cp] + crash_state["history"])[:8]
        crash_state["round_id"] += 1
        await asyncio.sleep(3.0)


async def run_pvp_pot(db):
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
                await con.execute(
                    "update users set avail = avail + $1, arena = 0 where id = $2",
                    b["amount"],
                    b["uid"],
                )
        return
    total_bank = sum(b["amount"] for b in bets)
    pick_ticket = random.uniform(0, total_bank)
    acc = 0.0
    winner_bet = bets[-1]
    for b in bets:
        acc += b["amount"]
        if pick_ticket <= acc:
            winner_bet = b
            break
    winner_id, winner_name = winner_bet["uid"], winner_bet["name"]
    prize = total_bank - max(1, int(total_bank * 0.1))
    pvp_pot["last_result"] = {
        "roundId": rid,
        "winnerId": winner_id,
        "name": winner_name,
        "prize": prize,
        "color": winner_bet["color"],
        "players": list(bets),
    }
    async with db.acquire() as con:
        async with con.transaction():
            await con.execute(
                "update users set arena = 0 where id = any($1::bigint[])", unique_uids
            )
            await con.execute(
                "update users set avail = avail + $1 where id = $2", prize, winner_id
            )
            await log_tx(con, winner_id, prize, f"PvP Арена (+{prize} ⭐)")
            await add_live_drop(con, winner_name, f"{prize} ⭐", "PvP Арена")


def register_game_routes(app: web.Application, get_db, verify_fn, bg_tasks: set):
    async def api_crash(request: web.Request):
        body = await request.json()
        tg_user = verify_fn(body.get("initData", ""))
        if not tg_user:
            return web.json_response({"ok": False, "error": "Auth error"}, status=401)
        uid, fname, action = (
            int(tg_user["id"]),
            (tg_user.get("first_name") or "Игрок")[:14],
            body.get("action"),
        )
        db = get_db()
        if action == "bet":
            if crash_state["status"] != "wait":
                return web.json_response({"ok": False, "error": "Жди следующий раунд!"})
            if any(b["uid"] == uid for b in crash_state["bets"]):
                return web.json_response({"ok": False, "error": "Ставка уже принята"})
            bet = int(body.get("bet", 1))
            if bet < 1 or bet > 5000:
                return web.json_response({"ok": False, "error": "Ставка от 1 до 5000 ⭐"})
            async with db.acquire() as con:
                async with con.transaction():
                    if (
                        await con.execute(
                            "update users set avail = avail - $1, wagered = wagered + $1 where id=$2 and avail >= $1",
                            bet,
                            uid,
                        )
                        == "UPDATE 0"
                    ):
                        return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                    await log_tx(con, uid, -bet, f"Краш ставка (-{bet} ⭐)")
                    new_avail = await con.fetchval("select avail from users where id=$1", uid)
            crash_state["bets"].append(
                {"uid": uid, "name": fname, "amount": bet, "cashed": False, "win": 0, "mult": 0}
            )
            return web.json_response({"ok": True, "avail": int(new_avail)})
        elif action == "cashout":
            if crash_state["status"] != "fly":
                return web.json_response({"ok": False, "error": "Ракета не в полёте"})
            b = next((x for x in crash_state["bets"] if x["uid"] == uid and not x["cashed"]), None)
            if not b:
                return web.json_response({"ok": False, "error": "Нет активной ставки"})
            elapsed = max(0.0, time.time() - crash_state["start_ts"])
            cur_mult = round(1.0 + elapsed * 0.22, 2)
            if cur_mult >= crash_state["crash_point"]:
                return web.json_response({"ok": False, "error": "Ракета уже взорвалась!"})
            win = max(1, int(round(b["amount"] * cur_mult)))
            b["cashed"], b["win"], b["mult"] = True, win, cur_mult
            async with db.acquire() as con:
                async with con.transaction():
                    await con.execute("update users set avail = avail + $1 where id=$2", win, uid)
                    await log_tx(con, uid, win, f"Краш x{cur_mult} (+{win} ⭐)")
                    await add_live_drop(con, fname, f"{win} ⭐ (x{cur_mult})", "Краш")
                    new_avail = await con.fetchval("select avail from users where id=$1", uid)
            return web.json_response({"ok": True, "win": win, "mult": cur_mult, "avail": int(new_avail)})
        return web.json_response({"ok": False, "error": "Ошибка"})

    async def api_cow(request: web.Request):
        body = await request.json()
        tg_user = verify_fn(body.get("initData", ""))
        if not tg_user:
            return web.json_response({"ok": False, "error": "Auth error"}, status=401)
        uid, fname, action = int(tg_user["id"]), tg_user.get("first_name", "Игрок"), body.get("action")
        db = get_db()
        if action == "start":
            if uid in cow_games:
                return web.json_response({"ok": False, "error": "Забег уже идёт"})
            bet = int(body.get("bet", 1))
            mode = body.get("mode", "normal")
            if mode not in COW_MODES:
                mode = "normal"
            if bet < 1 or bet > 2000:
                return web.json_response({"ok": False, "error": "Ставка от 1 до 2000 ⭐"})
            async with db.acquire() as con:
                async with con.transaction():
                    if (
                        await con.execute(
                            "update users set avail = avail - $1, wagered = wagered + $1 where id=$2 and avail >= $1",
                            bet,
                            uid,
                        )
                        == "UPDATE 0"
                    ):
                        return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                    await log_tx(con, uid, -bet, f"Коровка [{mode}] (-{bet} ⭐)")
                    new_avail = await con.fetchval("select avail from users where id=$1", uid)
            cow_games[uid] = {"bet": bet, "step": 0, "mode": mode}
            return web.json_response({"ok": True, "avail": int(new_avail), "step": 0, "bet": bet, "mode": mode})

        game = cow_games.get(uid)
        if not game:
            return web.json_response({"ok": False, "error": "Сначала нажми Старт!"})
        m_cfg = COW_MODES[game["mode"]]
        m_list = m_cfg["mults"]
        if action == "step":
            step = game["step"]
            if random.random() < (m_cfg["risk"] + step * 0.015):
                cow_games.pop(uid, None)
                new_avail = await db.fetchval("select avail from users where id=$1", uid)
                return web.json_response({"ok": True, "crashed": True, "step": step, "avail": int(new_avail)})
            next_step = step + 1
            cur_win = int(round(game["bet"] * m_list[next_step - 1]))
            if next_step >= len(m_list):
                cow_games.pop(uid, None)
                async with db.acquire() as con:
                    async with con.transaction():
                        await con.execute("update users set avail = avail + $1 where id=$2", cur_win, uid)
                        await log_tx(con, uid, cur_win, f"Коровка ФИНИШ (+{cur_win} ⭐)")
                        await add_live_drop(con, fname, f"{cur_win} ⭐", "Коровка")
                        new_avail = await con.fetchval("select avail from users where id=$1", uid)
                return web.json_response(
                    {"ok": True, "crashed": False, "finished": True, "step": next_step, "winAmount": cur_win, "avail": int(new_avail)}
                )
            game["step"] = next_step
            new_avail = await db.fetchval("select avail from users where id=$1", uid)
            return web.json_response(
                {"ok": True, "crashed": False, "finished": False, "step": next_step, "curWin": cur_win, "avail": int(new_avail)}
            )
        elif action == "cashout":
            if game["step"] == 0:
                return web.json_response({"ok": False, "error": "Сделай хотя бы 1 шаг!"})
            win_amount = int(round(game["bet"] * m_list[game["step"] - 1]))
            cow_games.pop(uid, None)
            async with db.acquire() as con:
                async with con.transaction():
                    await con.execute("update users set avail = avail + $1 where id=$2", win_amount, uid)
                    await log_tx(con, uid, win_amount, f"Коровка (+{win_amount} ⭐)")
                    await add_live_drop(con, fname, f"{win_amount} ⭐", "Коровка")
                    new_avail = await con.fetchval("select avail from users where id=$1", uid)
            return web.json_response({"ok": True, "winAmount": win_amount, "avail": int(new_avail)})
        return web.json_response({"ok": False, "error": "Ошибка"})

    async def api_upgrade(request: web.Request):
        body = await request.json()
        tg_user = verify_fn(body.get("initData", ""))
        if not tg_user:
            return web.json_response({"ok": False, "error": "Auth error"}, status=401)
        uid, fname = int(tg_user["id"]), tg_user.get("first_name", "Игрок")
        source, bet, inv_id = body.get("source", "stars"), int(body.get("bet", 0)), int(body.get("invId", 0))
        target_gift_key = body.get("targetGiftKey", "bear")
        t_gift = GIFTS.get(target_gift_key)
        if not t_gift:
            return web.json_response({"ok": False, "error": "Выбери приз"})
        db = get_db()
        async with db.acquire() as con:
            async with con.transaction():
                if source == "gift":
                    inv_item = await con.fetchrow(
                        "select * from inventory where id=$1 and user_id=$2 and status='active' for update",
                        inv_id,
                        uid,
                    )
                    if not inv_item:
                        return web.json_response({"ok": False, "error": "Подарок не найден"})
                    stake_val, stake_label = inv_item["price"], inv_item["title"]
                    if t_gift["price"] <= stake_val:
                        return web.json_response({"ok": False, "error": "Цель должна быть дороже ставки"})
                    await con.execute("update inventory set status='upgraded' where id=$1", inv_id)
                    await con.execute("update users set wagered = wagered + $1 where id=$2", stake_val, uid)
                else:
                    if bet < 1 or bet > 5000:
                        return web.json_response({"ok": False, "error": "Ставка от 1 до 5000 ⭐"})
                    if t_gift["price"] <= bet:
                        return web.json_response({"ok": False, "error": "Цель должна быть дороже ставки"})
                    if (
                        await con.execute(
                            "update users set avail = avail - $1, wagered = wagered + $1 where id=$2 and avail >= $1",
                            bet,
                            uid,
                        )
                        == "UPDATE 0"
                    ):
                        return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                    stake_val, stake_label = bet, f"{bet} ⭐"

                raw_chance = (stake_val / t_gift["price"]) * 85.0
                win_chance = round(min(75.0, max(0.01, raw_chance)), 2)
                is_win = random.uniform(0, 100) <= win_chance
                if is_win:
                    await con.execute(
                        "insert into inventory(user_id, gift_key, title, price) values($1, $2, $3, $4)",
                        uid,
                        target_gift_key,
                        t_gift["title"],
                        t_gift["price"],
                    )
                    await log_tx(con, uid, 0, f"Апгрейд -> {t_gift['title']} ПОБЕДА!")
                    await add_live_drop(con, fname, t_gift["title"], "Апгрейд")
                    win_label = t_gift["title"]
                else:
                    await log_tx(con, uid, 0, f"Апгрейд {stake_label} неудача")
                    win_label = ""
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        return web.json_response(
            {"ok": True, "win": is_win, "chance": win_chance, "winLabel": win_label, "avail": int(new_avail)}
        )

    async def api_open_case(request: web.Request):
        body = await request.json()
        tg_user = verify_fn(body.get("initData", ""))
        if not tg_user:
            return web.json_response({"ok": False, "error": "Auth error"}, status=401)
        uid, fname, case_id = int(tg_user["id"]), tg_user.get("first_name", "Игрок"), body.get("caseId")
        count = max(1, min(5, int(body.get("count", 1))))
        if case_id == "free":
            count = 1
        cfg = CASES.get(case_id)
        if not cfg:
            return web.json_response({"ok": False, "error": "Кейс не найден"})
        now_ts = int(time.time())
        cur = cfg.get("currency", "stars")
        total_cost = cfg["cost"] * count
        db = get_db()
        wins = []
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
                    if float(u["rub"]) < total_cost:
                        return web.json_response({"ok": False, "error": f"Недостаточно ₽ (нужно {total_cost} ₽)"})
                    await con.execute(
                        "update users set rub = rub - $1, wagered = wagered + $2 where id=$3",
                        total_cost,
                        int(total_cost),
                        uid,
                    )
                else:
                    if u["avail"] < total_cost:
                        return web.json_response({"ok": False, "error": f"Недостаточно звёзд (нужно {total_cost} ⭐)"})
                    await con.execute(
                        "update users set avail = avail - $1, wagered = wagered + $1 where id=$2",
                        total_cost,
                        uid,
                    )
                    await log_tx(con, uid, -total_cost, f"Кейс: {cfg['title']} x{count}")

                rewards = cfg["rewards"]
                for _ in range(count):
                    win = random.choices(rewards, weights=[r["weight"] for r in rewards], k=1)[0]
                    wins.append(win)
                    if win["type"] == "stars" and win["value"] > 0:
                        await con.execute("update users set avail = avail + $1 where id=$2", win["value"], uid)
                        await log_tx(con, uid, win["value"], f"Дроп ({cfg['title']}): {win['label']}")
                        await add_live_drop(con, fname, win["label"], cfg["title"])
                    elif win["type"] == "rub" and win["value"] > 0:
                        await con.execute("update users set rub = rub + $1 where id=$2", win["value"], uid)
                        await add_live_drop(con, fname, win["label"], cfg["title"])
                    elif win["type"] == "gift":
                        gkey = win.get("giftKey", "bear")
                        ginfo = GIFTS.get(gkey, {"title": win["value"], "price": 15})
                        await con.execute(
                            "insert into inventory(user_id, gift_key, title, price) values($1, $2, $3, $4)",
                            uid,
                            gkey,
                            ginfo["title"],
                            ginfo["price"],
                        )
                        await log_tx(con, uid, 0, f"Выбит подарок: {ginfo['title']}")
                        await add_live_drop(con, fname, win["label"], cfg["title"])
                row = await con.fetchrow("select avail, rub from users where id=$1", uid)
        return web.json_response(
            {
                "ok": True,
                "reward": wins[0],
                "rewards": wins,
                "avail": int(row["avail"]),
                "rub": float(row["rub"]),
                "allRewards": [r["label"] for r in rewards],
            }
        )

    async def api_pvp_bet(request: web.Request):
        body = await request.json()
        tg_user = verify_fn(body.get("initData", ""))
        if not tg_user:
            return web.json_response({"ok": False, "error": "Auth error"}, status=401)
        uid, fname, bet = int(tg_user["id"]), (tg_user.get("first_name") or "Игрок")[:14], int(body.get("bet", 0))
        if bet < 1 or bet > 5000:
            return web.json_response({"ok": False, "error": "Ставка от 1 до 5000 ⭐"})
        db = get_db()
        async with db.acquire() as con:
            async with con.transaction():
                if (
                    await con.execute(
                        "update users set avail = avail - $1, arena = arena + $1, wagered = wagered + $1 where id=$2 and avail >= $1",
                        bet,
                        uid,
                    )
                    == "UPDATE 0"
                ):
                    return web.json_response({"ok": False, "error": "Недостаточно звёзд"})
                await log_tx(con, uid, -bet, f"PvP Арена (-{bet} ⭐)")
                new_avail = await con.fetchval("select avail from users where id=$1", uid)
        existing = next((b for b in pvp_pot["bets"] if b["uid"] == uid), None)
        if existing:
            existing["amount"] += bet
        else:
            pvp_pot["bets"].append(
                {
                    "uid": uid,
                    "name": fname,
                    "amount": bet,
                    "color": PVP_COLORS[len(pvp_pot["bets"]) % len(PVP_COLORS)],
                }
            )
        if len({b["uid"] for b in pvp_pot["bets"]}) >= 2 and pvp_pot["end_ts"] == 0:
            pvp_pot["end_ts"] = int(time.time()) + ARENA_WAIT
            t = asyncio.create_task(run_pvp_pot(db))
            bg_tasks.add(t)
            t.add_done_callback(bg_tasks.discard)
        return web.json_response({"ok": True, "avail": int(new_avail)})

    app.router.add_post("/api/crash", api_crash)
    app.router.add_post("/api/cow", api_cow)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/pvp_bet", api_pvp_bet)
COW_MODES = {
    "easy": {"risk": 0.22, "mults": [1.25, 1.58, 2.00, 2.55, 3.30, 4.35, 5.80]},
    "normal": {"risk": 0.33, "mults": [1.45, 2.15, 3.20, 4.85, 7.50, 11.8, 18.5]},
    "hard": {"risk": 0.48, "mults": [1.85, 3.50, 6.80, 13.5, 27.0, 55.0, 115.0]},
    "hardcore": {"risk": 0.68, "mults": [2.90, 8.80, 27.0, 85.0, 260.0, 800.0, 2500.0]},
}

GIFTS = {
    "bear": {"title": "Мишка", "price": 15, "is_nft": False, "icon": "🧸"},
    "heart": {"title": "Сердце", "price": 15, "is_nft": False, "icon": "💝"},
    "rose": {"title": "Роза", "price": 25, "is_nft": False, "icon": "🌹"},
    "gift": {"title": "Подарок", "price": 25, "is_nft": False, "icon": "🎁"},
    "cake": {"title": "Торт", "price": 50, "is_nft": False, "icon": "🎂"},
    "rocket": {"title": "Ракета", "price": 50, "is_nft": False, "icon": "🚀"},
    "trophy": {"title": "Кубок", "price": 100, "is_nft": False, "icon": "🏆"},
    "diamond": {"title": "Бриллиант", "price": 100, "is_nft": False, "icon": "💎"},
    "nft_lolpop": {"title": "Lol Pop NFT", "price": 150, "is_nft": True, "icon": "🍭"},
    "nft_calendar": {"title": "Desk Calendar NFT", "price": 180, "is_nft": True, "icon": "📅"},
    "nft_candle": {"title": "B-Day Candle NFT", "price": 200, "is_nft": True, "icon": "🕯️"},
    "nft_hat": {"title": "Top Hat NFT", "price": 350, "is_nft": True, "icon": "🎩"},
    "nft_watch": {"title": "Swiss Watch NFT", "price": 550, "is_nft": True, "icon": "⌚"},
    "nft_signet": {"title": "Signet Ring NFT", "price": 750, "is_nft": True, "icon": "💍"},
    "nft_cigar": {"title": "Vintage Cigar NFT", "price": 1100, "is_nft": True, "icon": "🍾"},
    "nft_cap": {"title": "Durov's Cap NFT", "price": 2500, "is_nft": True, "icon": "🧢"},
    "nft_pepe": {"title": "Plush Pepe NFT", "price": 10000, "is_nft": True, "icon": "🐸"},
}

CASES = {
    "free": {"title": "Бесплатный (24ч)", "cost": 0, "currency": "stars", "badge": "FREE", "theme": "green", "rewards": [
        {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 62.0}, {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 25.0},
        {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 9.0}, {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 3.8},
        {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 0.2}]},
    "farm": {"title": "Фарм Кейс", "cost": 1, "currency": "stars", "badge": "1 ⭐", "theme": "red", "rewards": [
        {"label": "0 ⭐", "type": "stars", "value": 0, "weight": 36.0}, {"label": "1 ⭐", "type": "stars", "value": 1, "weight": 38.0},
        {"label": "2 ⭐", "type": "stars", "value": 2, "weight": 19.0}, {"label": "3 ⭐", "type": "stars", "value": 3, "weight": 5.8},
        {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 1.2}]},
    "rubcase": {"title": "Рублёвый Кейс", "cost": 15, "currency": "rub", "badge": "15 ₽", "theme": "emerald", "rewards": [
        {"label": "5 ₽", "type": "rub", "value": 5, "weight": 45.0}, {"label": "15 ₽", "type": "rub", "value": 15, "weight": 30.0},
        {"label": "30 ₽", "type": "rub", "value": 30, "weight": 16.0}, {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 7.0},
        {"label": "75 ₽", "type": "rub", "value": 75, "weight": 2.0}]},
    "toncase": {"title": "TON Case", "cost": 10, "currency": "stars", "badge": "TON • 10 ⭐", "theme": "cyan", "rewards": [
        {"label": "4 ⭐", "type": "stars", "value": 4, "weight": 46.0}, {"label": "10 ⭐", "type": "stars", "value": 10, "weight": 30.0},
        {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 15.0}, {"label": "🌹 Роза", "type": "gift", "giftKey": "rose", "value": "Роза", "weight": 7.0},
        {"label": "🚀 Ракета", "type": "gift", "giftKey": "rocket", "value": "Ракета", "weight": 1.7}, {"label": "💎 Бриллиант", "type": "gift", "giftKey": "diamond", "value": "Бриллиант", "weight": 0.3}]},
    "giftbox": {"title": "Gift Box", "cost": 15, "currency": "stars", "badge": "15 ⭐", "theme": "pink", "rewards": [
        {"label": "5 ⭐", "type": "stars", "value": 5, "weight": 42.0}, {"label": "🧸 Мишка", "type": "gift", "giftKey": "bear", "value": "Мишка", "weight": 25.0},
        {"label": "💝 Сердце", "type": "gift", "giftKey": "heart", "value": "Сердце", "weight": 19.0}, {"label": "🌹 Роза", "type": "gift", "giftKey": "rose", "value": "Роза", "weight": 10.0},
        {"label": "🎂 Торт", "type": "gift", "giftKey": "cake", "value": "Торт", "weight": 4.0}]},
    "luxury": {"title": "Luxury NFT", "cost": 50, "currency": "stars", "badge": "NFT • 50 ⭐", "theme": "purple", "rewards": [
        {"label": "15 ⭐", "type": "stars", "value": 15, "weight": 54.0}, {"label": "25 ⭐", "type": "stars", "value": 25, "weight": 35.0},
        {"label": "🍭 Lol Pop NFT", "type": "gift", "giftKey": "nft_lolpop", "value": "Lol Pop NFT", "weight": 6.5}, {"label": "📅 Calendar NFT", "type": "gift", "giftKey": "nft_calendar", "value": "Desk Calendar NFT", "weight": 3.5},
        {"label": "🕯️ Candle NFT", "type": "gift", "giftKey": "nft_candle", "value": "B-Day Candle NFT", "weight": 1.0}]},
    "durov": {"title": "Durov's Case", "cost": 150, "currency": "stars", "badge": "150 ⭐", "theme": "blue", "rewards": [
        {"label": "50 ⭐", "type": "stars", "value": 50, "weight": 52.0}, {"label": "🏆 Кубок", "type": "gift", "giftKey": "trophy", "value": "Кубок", "weight": 26.0},
        {"label": "🎩 Top Hat NFT", "type": "gift", "giftKey": "nft_hat", "value": "Top Hat NFT", "weight": 14.0}, {"label": "⌚ Watch NFT", "type": "gift", "giftKey": "nft_watch", "value": "Swiss Watch NFT", "weight": 7.0},
        {"label": "🧢 Durov's Cap", "type": "gift", "giftKey": "nft_cap", "value": "Durov's Cap NFT", "weight": 1.0}]},
    "pepe": {"title": "Pepe Royal", "cost": 500, "currency": "stars", "badge": "VIP • 500 ⭐", "theme": "gold", "rewards": [
        {"label": "150 ⭐", "type": "stars", "value": 150, "weight": 55.0}, {"label": "⌚ Watch NFT", "type": "gift", "giftKey": "nft_watch", "value": "Swiss Watch NFT", "weight": 27.0},
        {"label": "💍 Signet Ring", "type": "gift", "giftKey": "nft_signet", "value": "Signet Ring NFT", "weight": 12.5}, {"label": "🍾 Vintage Cigar", "type": "gift", "giftKey": "nft_cigar", "value": "Vintage Cigar NFT", "weight": 5.0},
        {"label": "🐸 Plush Pepe", "type": "gift", "giftKey": "nft_pepe", "value": "Plush Pepe NFT", "weight": 0.5}]},
}

SCHEMA = """
create table if not exists users(id bigint primary key, username text, first_name text, avail int not null default 0, rub numeric(12,2) not null default 0, wagered bigint not null default 0, ref_by bigint, banned bool not null default false, last_free_case bigint not null default 0, sub_main bool not null default false, arena int not null default 0, created timestamptz not null default now());
alter table users add column if not exists first_name text;
alter table users add column if not exists rub numeric(12,2) not null default 0;
alter table users add column if not exists wagered bigint not null default 0;
alter table users add column if not exists last_free_case bigint not null default 0;
alter table users add column if not exists sub_main bool not null default false;
alter table users add column if not exists arena int not null default 0;
create table if not exists inventory(id serial primary key, user_id bigint not null, gift_key text not null, title text not null, price int not null, status text not null default 'active', created timestamptz not null default now());
create table if not exists tasks(id serial primary key, owner_id bigint, chat text not null, title text not null default 'Подписка на канал', total int not null, left_count int not null, active bool not null default true);
create table if not exists completions(task_id int, user_id bigint, created timestamptz not null default now(), primary key(task_id, user_id));
create table if not exists payments(charge_id text primary key, user_id bigint, stars int);
create table if not exists ton_txs(tx_hash text primary key, user_id bigint, ton_amount numeric, stars int, created timestamptz not null default now());
create table if not exists requests(id serial primary key, user_id bigint, kind text, item text, title text, price int, status text not null default 'new', created timestamptz not null default now());
create table if not exists history(id serial primary key, user_id bigint, amount int, reason text, created timestamptz not null default now());
create table if not exists promos(code text primary key, reward int not null, uses_left int not null, created timestamptz not null default now());
create table if not exists promo_uses(code text, user_id bigint, created timestamptz not null default now(), primary key(code, user_id));
create table if not exists drops(id serial primary key, user_name text not null, prize text not null, source text not null default 'Кейс', created timestamptz not null default now());
"""
