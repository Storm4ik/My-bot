import asyncio, json, logging, os, random
from threading import Thread

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject
from aiogram.types import LabeledPrice
from flask import Flask

TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

SET_FILE = "settings.json"
logging.basicConfig(level=logging.INFO)

DEFAULT_SETTINGS = {
    "enabled": True,
    "replies": ["🌙 Хозяин сейчас не на связи. Твоё сообщение получено — отвечу позже!"],
    "greeting": "Привет, {name}! 👋 Хозяина нет на связи, я его автоответчик. Пиши — всё запомню 😉",
    "users": {},
    "banned": [],
    "conns": {},
}

def load_settings():
    data = json.loads(json.dumps(DEFAULT_SETTINGS))
    env_reply = os.getenv("AUTO_REPLY")
    if env_reply:
        data["replies"] = [env_reply]
    try:
        with open(SET_FILE, encoding="utf-8") as f:
            data.update(json.load(f))
    except (FileNotFoundError, ValueError):
        pass
    return data

def save_settings():
    with open(SET_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)

settings = load_settings()
bot = Bot(token=TOKEN)
dp = Dispatcher()

def is_owner(m) -> bool:
    return OWNER_ID and m.from_user.id == OWNER_ID

async def send_typing(chat_id, conn_id=None):
    # Показывает "печатает..." в чате, пока бот готовит ответ
    try:
        await bot.send_chat_action(
            chat_id=chat_id, action="typing", business_connection_id=conn_id
        )
    except Exception:
        pass

def remember_user(m):
    uid = str(m.from_user.id)
    u = settings["users"].get(uid, {"name": m.from_user.first_name, "count": 0})
    u["name"] = m.from_user.first_name
    u["count"] = u.get("count", 0) + 1
    settings["users"][uid] = u
    save_settings()

def is_banned(uid) -> bool:
    return int(uid) in settings["banned"]

def main_menu():
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="✍️ Добавить фразу", callback_data="add_hint")],
        [types.InlineKeyboardButton(
            text="🛑 Выключить" if settings["enabled"] else "✅ Включить",
            callback_data="toggle")],
        [types.InlineKeyboardButton(text="📝 Список фраз", callback_data="list_phrases")],
        [types.InlineKeyboardButton(text="🚪 Приветствие", callback_data="greet_hint")],
        [types.InlineKeyboardButton(text="🛡 Админ-меню", callback_data="admin")],
        [types.InlineKeyboardButton(text="📋 Команды", callback_data="commands")],
        [types.InlineKeyboardButton(text="⭐ Поддержать проект", callback_data="donate")],
    ])

def admin_menu():
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="👥 Кто писал боту", callback_data="users_list")],
        [types.InlineKeyboardButton(text="🚫 Заблокированные", callback_data="bans_list")],
        [types.InlineKeyboardButton(text="🔗 Подключения секретаря", callback_data="conns_list")],
        [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")],
    ])

COMMANDS_TEXT = (
    "📋 <b>Команды</b>\n\n"
    "/list — показать фразы\n"
    "/del номер — удалить фразу\n"
    "/clear — удалить все фразы\n"
    "/greeting текст — приветствие для гостей\n"
    "/on — включить автоответчик\n"
    "/off — выключить автоответчик\n"
    "/status — текущие настройки\n"
    "/menu — меню с кнопками\n"
    "/admin — админ-меню\n"
    "/users — кто писал боту\n"
    "/ban ID — заблокировать\n"
    "/unban ID — разблокировать\n"
    "/conns — подключения секретаря\n"
    "/myid — твой ID"
)

MENU_TEXT = (
    "⚙️ <b>Меню хозяина</b>\n\n"
    "✍️ Напиши мне фразу — она добавится в ответы гостям.\n"
    "Все настройки — в кнопках ниже 👇"
)

ADMIN_TEXT = "🛡 <b>Админ-меню</b>\n\nЗдесь только ты: видно всех, кто писал боту, подключения и блокировки."

@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    if is_owner(m):
        await m.answer(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())
    else:
        await m.answer(settings["greeting"].format(name=m.from_user.first_name))

@dp.message(Command("menu"))
async def cmd_menu(m: types.Message):
    if is_owner(m):
        await m.answer(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("admin"))
async def cmd_admin(m: types.Message):
    if is_owner(m):
        await m.answer(ADMIN_TEXT, parse_mode="HTML", reply_markup=admin_menu())

@dp.message(Command("help"))
async def cmd_help(m: types.Message):
    if is_owner(m):
        await m.answer(COMMANDS_TEXT, parse_mode="HTML")
    else:
        await m.answer(settings["greeting"].format(name=m.from_user.first_name))

@dp.message(Command("myid"))
async def cmd_myid(m: types.Message):
    await m.answer(f"🪪 Твой ID: <code>{m.from_user.id}</code>", parse_mode="HTML")

@dp.message(Command("users"))
async def cmd_users(m: types.Message):
    if not is_owner(m):
        return
    await send_users(m)

def users_keyboard():
    rows = []
    for uid, u in settings["users"].items():
        if int(uid) in settings["banned"]:
            rows.append([types.InlineKeyboardButton(
                text=f"🚫 {u['name']} ({uid}) — забанен", callback_data="noop")])
        else:
            rows.append([types.InlineKeyboardButton(
                text=f"🚫 {u['name']} ({uid})", callback_data=f"ban:{uid}")])
    return types.InlineKeyboardMarkup(inline_keyboard=rows) if rows else None

def send_users_text():
    if not settings["users"]:
        return "👥 Пока никто не писал боту. Как напишут — появятся здесь."
    lines = []
    for uid, u in settings["users"].items():
        ban = " 🚫" if int(uid) in settings["banned"] else ""
        lines.append(f"• {u['name']} — ID <code>{uid}</code> ({u['count']} сообщ.){ban}")
    return "👥 <b>Писали боту:</b>\n\n" + "\n".join(lines) + "\n\n🚫 Нажми на имя, чтобы заблокировать."

async def send_users(m: types.Message):
    await m.answer(send_users_text(), parse_mode="HTML", reply_markup=users_keyboard())

@dp.message(Command("ban"))
async def cmd_ban(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args or not command.args.strip().lstrip("-").isdigit():
        await m.answer("🚫 Напиши так: <code>/ban 123456789</code> — ID из /users", parse_mode="HTML")
        return
    uid = int(command.args.strip())
    if uid == OWNER_ID:
        await m.answer("😎 Себя забанить нельзя.")
        return
    if uid not in settings["banned"]:
        settings["banned"].append(uid)
        save_settings()
        name = settings["users"].get(str(uid), {}).get("name", "неизвестный")
        await m.answer(f"🚫 Заблокировал {name} (ID {uid}) — бот больше не отвечает ему.")
    else:
        await m.answer("Этот пользователь уже заблокирован.")

@dp.message(Command("unban"))
async def cmd_unban(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args or not command.args.strip().isdigit():
        await m.answer("♻️ Напиши так: <code>/unban 123456789</code>", parse_mode="HTML")
        return
    uid = int(command.args.strip())
    if uid in settings["banned"]:
        settings["banned"].remove(uid)
        save_settings()
        await m.answer(f"♻️ Разблокировал ID {uid}.")
    else:
        await m.answer("Такого в блоке нет. Список: /users")

@dp.message(Command("conns"))
async def cmd_conns(m: types.Message):
    if not is_owner(m):
        return
    await send_conns(m)

def send_conns_text():
    if not settings["conns"]:
        return "🔗 Подключений ещё нет. Добавь бота в «Настройки → Автоматизация чатов»."
    lines = []
    for cid, c in settings["conns"].items():
        state = "✅ активен" if c["enabled"] else "🛑 отключён"
        lines.append(f"• {c['name']} — {state} (с {c['date']})")
    return "🔗 <b>Подключения секретаря:</b>\n\n" + "\n".join(lines)

async def send_conns(m: types.Message):
    await m.answer(send_conns_text(), parse_mode="HTML")

@dp.message(Command("list"))
async def cmd_list(m: types.Message):
    if not is_owner(m):
        return
    await show_list(m)

async def list_keyboard():
    if not settings["replies"]:
        return None
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text=f"🗑 {i}", callback_data=f"del:{i}")]
        for i in range(1, len(settings["replies"]) + 1)
    ])

async def show_list(m: types.Message):
    if not settings["replies"]:
        await m.answer("📝 Список пуст. Нажми «✍️ Добавить фразу» и напиши мне текст!")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await m.answer(
        f"📝 <b>Фразы для гостей ({len(settings['replies'])}):</b>\n\n{lines}\n\n🗑 Нажми на номер, чтобы удалить фразу.",
        parse_mode="HTML", reply_markup=await list_keyboard(),
    )

@dp.message(Command("del"))
async def cmd_del(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args or not command.args.strip().isdigit():
        await m.answer("🗑 Напиши так: <code>/del 2</code>", parse_mode="HTML")
        return
    idx = int(command.args.strip()) - 1
    if 0 <= idx < len(settings["replies"]):
        removed = settings["replies"].pop(idx)
        save_settings()
        await m.answer(f"🗑 Удалил фразу:\n«{removed}»\n\nОсталось: {len(settings['replies'])}")
    else:
        await m.answer(f"❌ Нет фразы с номером {idx + 1}. Список: /list")

@dp.message(Command("clear"))
async def cmd_clear(m: types.Message):
    if not is_owner(m):
        return
    count = len(settings["replies"])
    settings["replies"] = []
    save_settings()
    await m.answer(f"🧹 Удалил все фразы ({count} шт.). Теперь напиши мне новые!")

@dp.message(Command("greeting"))
async def cmd_greeting(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args:
        await m.answer("🚪 Напиши так: <code>/greeting Привет! Скоро вернусь</code>", parse_mode="HTML")
        return
    settings["greeting"] = command.args + " {name}"
    save_settings()
    await m.answer("✅ Приветствие обновлено! Проверь его командой /help")

@dp.message(Command("on"))
async def cmd_on(m: types.Message):
    if not is_owner(m):
        return
    settings["enabled"] = True
    save_settings()
    await m.answer("✅ Автоответчик включён — я на страже!")

@dp.message(Command("off"))
async def cmd_off(m: types.Message):
    if not is_owner(m):
        return
    settings["enabled"] = False
    save_settings()
    await m.answer("🛑 Автоответчик выключен — гости получат тишину.")

@dp.message(Command("status"))
async def cmd_status(m: types.Message):
    if not is_owner(m):
        return
    state = "✅ ВКЛЮЧЁН" if settings["enabled"] else "🛑 ВЫКЛЮЧЕН"
    phrases = "\n".join(f"  • {t}" for t in settings["replies"]) or "  (пока ни одной)"
    await m.answer(
        f"📊 <b>Статус:</b> {state}\n\n✍️ <b>Фразы ({len(settings['replies'])}):</b>\n{phrases}",
        parse_mode="HTML",
    )

@dp.callback_query(F.data == "admin")
async def cb_admin(c: types.CallbackQuery):
    await c.answer()
    await c.message.edit_text(ADMIN_TEXT, parse_mode="HTML", reply_markup=admin_menu())

@dp.callback_query(F.data == "back_main")
async def cb_back(c: types.CallbackQuery):
    await c.answer()
    await c.message.edit_text(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "users_list")
async def cb_users(c: types.CallbackQuery):
    await c.answer()
    await c.message.edit_text(send_users_text(), parse_mode="HTML", reply_markup=users_keyboard())

@dp.callback_query(F.data == "bans_list")
async def cb_bans(c: types.CallbackQuery):
    await c.answer()
    if not settings["banned"]:
        await c.message.edit_text("🚫 Заблокированных нет.", reply_markup=admin_menu())
        return
    rows = []
    for uid in settings["banned"]:
        name = settings["users"].get(str(uid), {}).get("name", str(uid))
        rows.append([types.InlineKeyboardButton(text=f"♻️ Разблокировать {name}", callback_data=f"unban:{uid}")])
    rows.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="admin")])
    await c.message.edit_text("🚫 <b>Заблокированные:</b>", parse_mode="HTML",
                              reply_markup=types.InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data == "conns_list")
async def cb_conns(c: types.CallbackQuery):
    await c.answer()
    await c.message.edit_text(send_conns_text(), parse_mode="HTML", reply_markup=admin_menu())

@dp.callback_query(F.data == "noop")
async def cb_noop(c: types.CallbackQuery):
    await c.answer("Этот пользователь уже заблокирован", show_alert=False)

@dp.callback_query(F.data.startswith("ban:"))
async def cb_ban(c: types.CallbackQuery):
    uid = int(c.data.split(":")[1])
    if uid not in settings["banned"]:
        settings["banned"].append(uid)
        save_settings()
        name = settings["users"].get(str(uid), {}).get("name", str(uid))
        await c.answer(f"🚫 Заблокировал {name}", show_alert=False)
        await c.message.edit_text(send_users_text(), parse_mode="HTML", reply_markup=users_keyboard())
    else:
        await c.answer("Уже заблокирован", show_alert=False)

@dp.callback_query(F.data.startswith("unban:"))
async def cb_unban(c: types.CallbackQuery):
    uid = int(c.data.split(":")[1])
    if uid in settings["banned"]:
        settings["banned"].remove(uid)
        save_settings()
        await c.answer("♻️ Разблокирован", show_alert=False)
    await cb_bans(c)

@dp.callback_query(F.data == "add_hint")
async def cb_add(c: types.CallbackQuery):
    await c.answer()
    await c.message.answer("✍️ Напиши мне любую фразу обычным сообщением — она сразу попадёт в ответы гостям!")

@dp.callback_query(F.data == "toggle")
async def cb_toggle(c: types.CallbackQuery):
    settings["enabled"] = not settings["enabled"]
    save_settings()
    state = "включён ✅" if settings["enabled"] else "выключен 🛑"
    await c.answer(f"Автоответчик {state}", show_alert=False)
    await c.message.edit_text(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "list_phrases")
async def cb_list(c: types.CallbackQuery):
    await c.answer()
    if not settings["replies"]:
        await c.message.answer("📝 Список пуст. Нажми «✍️ Добавить фразу»!")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await c.message.answer(
        f"📝 <b>Фразы для гостей ({len(settings['replies'])}):</b>\n\n{lines}\n\n🗑 Нажми на номер, чтобы удалить фразу.",
        parse_mode="HTML", reply_markup=await list_keyboard(),
    )

@dp.callback_query(F.data.startswith("del:"))
async def cb_del(c: types.CallbackQuery):
    idx = int(c.data.split(":")[1]) - 1
    if 0 <= idx < len(settings["replies"]):
        removed = settings["replies"].pop(idx)
        save_settings()
        await c.answer(f"🗑 Удалил: «{removed}»", show_alert=False)
        lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1)) or "Список пуст"
        kb = await list_keyboard()
        await c.message.edit_text(
            f"📝 <b>Фразы для гостей ({len(settings['replies'])}):</b>\n\n{lines}",
            parse_mode="HTML", reply_markup=kb,
        )
    else:
        await c.answer("Фраза уже удалена", show_alert=False)

@dp.callback_query(F.data == "greet_hint")
async def cb_greet(c: types.CallbackQuery):
    await c.answer()
    await c.message.answer(
        "🚪 Текущее приветствие:\n«" + settings["greeting"].replace("{name}", "Имя") + "»\n\n"
        "Изменить: <code>/greeting Новый текст</code>",
        parse_mode="HTML",
    )

@dp.callback_query(F.data == "commands")
async def cb_commands(c: types.CallbackQuery):
    await c.answer()
    await c.message.answer(COMMANDS_TEXT, parse_mode="HTML")

@dp.callback_query(F.data == "donate")
async def cb_donate(c: types.CallbackQuery):
    await c.answer()
    try:
        await bot.send_invoice(
            chat_id=c.from_user.id,
            title="Поддержать проект",
            description="Твои звёзды помогают боту жить на Render и развиваться 🚀",
            payload="donate",
            currency="XTR",
            prices=[LabeledPrice(label="Поддержка", amount=25)],
        )
    except Exception:
        logging.exception("Не удалось отправить счёт на звёзды")

@dp.pre_checkout_query()
async def pre_checkout(q: types.PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def paid(m: types.Message):
    await m.answer("⭐ Спасибо за поддержку! Ты невероятный 🚀")

@dp.business_connection()
async def on_business_connection(conn: types.BusinessConnection):
    settings["conns"][conn.id] = {
        "name": (conn.user.first_name if conn.user else None) or "Хозяин",
        "enabled": bool(conn.is_enabled),
        "date": conn.date.strftime("%d.%m.%Y %H:%M"),
    }
    save_settings()
    if conn.is_enabled:
        text = (
            "🔌 <b>Бот подключён как секретарь!</b>\n\n"
            "Теперь я отвечаю гостям в твоих личных чатах от твоего имени.\n"
            "Открыть меню: /menu · Админка: /admin"
        )
    else:
        text = "🛑 Подключение секретаря отключено. Автоответы от твоего имени больше не уходят."
    try:
        await bot.send_message(chat_id=conn.user_chat_id, text=text, parse_mode="HTML")
    except Exception:
        logging.exception("Не удалось отправить уведомление о подключении")

@dp.message()
async def auto_reply(m: types.Message):
    if is_owner(m):
        if m.text:
            settings["replies"].append(m.text)
            if not settings["enabled"]:
                settings["enabled"] = True
            save_settings()
            await m.answer(
                f"✅ <b>Добавил!</b> Теперь фраз {len(settings['replies'])}.\n\n«{m.text}»\n\n"
                f"📝 Список — /list · 🗑 Удалить — /del номер · 🛑 Выключить — /off",
                parse_mode="HTML",
            )
        return
    remember_user(m)
    if is_banned(m.from_user.id):
        return
    if settings["enabled"] and settings["replies"]:
        await send_typing(m.chat.id)
        await m.answer(random.choice(settings["replies"]))

@dp.business_message()
async def business_reply(m):
    if is_owner(m) or is_banned(m.from_user.id):
        return
    remember_user(m)
    if settings["enabled"] and settings["replies"]:
        await send_typing(m.chat.id, m.business_connection_id)
        try:
            await bot.send_message(
                chat_id=m.chat.id,
                text=random.choice(settings["replies"]),
                business_connection_id=m.business_connection_id,
            )
        except Exception:
            logging.exception("Не удалось ответить в бизнес-чате")

app = Flask(__name__)

@app.route("/")
def home():
    return "бот живой", 200

def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    Thread(target=run_flask, daemon=True).start()
    asyncio.run(main())
