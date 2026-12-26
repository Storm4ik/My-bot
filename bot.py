
import asyncio, json, logging, os, random, re, time
from threading import Thread
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject
from aiogram.types import LabeledPrice, BotCommand, BotCommandScopeDefault, BotCommandScopeChat
from flask import Flask

TOKEN = os.getenv("BOT_TOKEN")
CREATOR_USERNAME = "Ghrfh4"   # без @

SET_FILE = "settings.json"
logging.basicConfig(level=logging.INFO)

DEFAULT_SETTINGS = {
    "enabled": True,
    "replies": ["🌙 Хозяин сейчас не на связи. Твоё сообщение получено — отвечу позже!"],
    "greeting": "Привет, {name}! 👋 Хозяина нет на связи, я его автоответчик. Пиши — всё запомню 😉",
    "users": {},
    "banned": [],
    "conns": {},
    "templates": {},
    "mutes": {},       # "chat_id:user_id" -> until
    "clone": {},
    "auto": {},
    "autochat": {},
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

# ---------- ПРОВЕРКА СОЗДАТЕЛЯ ПО USERNAME ----------
def is_owner(m) -> bool:
    return (m.from_user.username or "").lower() == CREATOR_USERNAME.lower()

def owner_cb(c: types.CallbackQuery) -> bool:
    return (c.from_user.username or "").lower() == CREATOR_USERNAME.lower()

async def send_typing(chat_id, conn_id=None):
    try:
        await bot.send_chat_action(chat_id=chat_id, action="typing", business_connection_id=conn_id)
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

def mute_key(chat_id, user_id) -> str:
    return f"{chat_id}:{user_id}"

def is_muted(chat_id, user_id) -> bool:
    key = mute_key(chat_id, user_id)
    until = settings["mutes"].get(key)
    if not until:
        return False
    if time.time() >= until:
        settings["mutes"].pop(key, None)
        save_settings()
        return False
    return True

# ---------- МЕНЮ (без кнопки админки) ----------
def main_menu():
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="✍️ Добавить фразу", callback_data="add_hint")],
        [types.InlineKeyboardButton(
            text="🛑 Выключить" if settings["enabled"] else "✅ Включить",
            callback_data="toggle")],
        [types.InlineKeyboardButton(text="📝 Список фраз", callback_data="list_phrases")],
        [types.InlineKeyboardButton(text="🚪 Приветствие", callback_data="greet_hint")],
        [types.InlineKeyboardButton(text="📋 Все команды", callback_data="commands")],
        [types.InlineKeyboardButton(text="⭐ Поддержать проект", callback_data="donate")],
    ])

COMMANDS_TEXT = (
    "📋 <b>Команды</b>\n\n"
    "<b>🔧 Только создатель (@Ghrfh4):</b>\n"
    "/admin — админ-панель (список всех пользователей)\n"
    "/users — список пользователей\n"
    "/ban ID — забанить\n"
    "/unban ID — разбанить\n"
    "/on /off /status\n"
    "/list /del N /clear /greeting текст\n"
    "/conns\n\n"
    "<b>👤 Для всех:</b>\n"
    "/myid — твой ID\n"
    ".t1..t10 / .calc / .rd / .word / .ttt / анимации\n"
)

MENU_TEXT = "⚙️ <b>Меню создателя</b>\n\n✍️ Напиши мне фразу — она добавится в ответы собеседникам.\nВсе настройки — в кнопках ниже 👇"

def admin_panel_text():
    if not settings["users"]:
        users_block = "👥 Пока никто не писал боту."
    else:
        lines = []
        for uid, u in settings["users"].items():
            ban = " 🚫" if int(uid) in settings["banned"] else ""
            lines.append(f"• {u['name']} — ID <code>{uid}</code> ({u['count']} сообщ.){ban}")
        users_block = "👥 <b>Пользователи:</b>\n" + "\n".join(lines)
    return (
        "🛡 <b>Админ-панель</b>\n\n"
        f"{users_block}\n\n"
        "Команды:\n"
        "/ban ID — забанить\n"
        "/unban ID — разбанить\n"
        "/users — обновить список"
    )

# ---------- БАЗОВЫЕ КОМАНДЫ ----------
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
    if not is_owner(m):
        return  # молчит для всех остальных
    await m.answer(admin_panel_text(), parse_mode="HTML")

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
    await m.answer(admin_panel_text(), parse_mode="HTML")

@dp.message(Command("ban"))
async def cmd_ban(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args or not command.args.strip().lstrip("-").isdigit():
        await m.answer("🚫 Напиши так: <code>/ban 123456789</code>", parse_mode="HTML")
        return
    uid = int(command.args.strip())
    if uid == m.from_user.id:
        await m.answer("😎 Себя забанить нельзя.")
        return
    if uid not in settings["banned"]:
        settings["banned"].append(uid)
        save_settings()
        name = settings["users"].get(str(uid), {}).get("name", "неизвестный")
        await m.answer(f"🚫 Заблокировал {name} (ID {uid})")
    else:
        await m.answer("Уже заблокирован.")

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
        await m.answer("Такого в блоке нет.")

@dp.message(Command("conns"))
async def cmd_conns(m: types.Message):
    if not is_owner(m):
        return
    if not settings["conns"]:
        await m.answer("🔗 Подключений ещё нет.")
        return
    lines = []
    for cid, c in settings["conns"].items():
        state = "✅ активен" if c["enabled"] else "🛑 отключён"
        lines.append(f"• {c['name']} — {state} (с {c['date']})")
    await m.answer("🔗 <b>Подключения секретаря:</b>\n\n" + "\n".join(lines), parse_mode="HTML")

@dp.message(Command("list"))
async def cmd_list(m: types.Message):
    if not is_owner(m):
        return
    if not settings["replies"]:
        await m.answer("📝 Список пуст.")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await m.answer(f"📝 <b>Фразы ({len(settings['replies'])}):</b>\n\n{lines}", parse_mode="HTML")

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
        await m.answer(f"🗑 Удалил: «{removed}»\nОсталось: {len(settings['replies'])}")
    else:
        await m.answer(f"❌ Нет фразы с номером {idx + 1}.")

@dp.message(Command("clear"))
async def cmd_clear(m: types.Message):
    if not is_owner(m):
        return
    count = len(settings["replies"])
    settings["replies"] = []
    save_settings()
    await m.answer(f"🧹 Удалил все фразы ({count} шт.).")

@dp.message(Command("greeting"))
async def cmd_greeting(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args:
        await m.answer("🚪 Напиши так: <code>/greeting Привет! Скоро вернусь</code>", parse_mode="HTML")
        return
    settings["greeting"] = command.args + " {name}"
    save_settings()
    await m.answer("✅ Приветствие обновлено!")

@dp.message(Command("on"))
async def cmd_on(m: types.Message):
    if not is_owner(m):
        return
    settings["enabled"] = True
    save_settings()
    await m.answer("✅ Автоответчик включён!")

@dp.message(Command("off"))
async def cmd_off(m: types.Message):
    if not is_owner(m):
        return
    settings["enabled"] = False
    save_settings()
    await m.answer("🛑 Автоответчик выключен.")

@dp.message(Command("status"))
async def cmd_status(m: types.Message):
    if not is_owner(m):
        return
    state = "✅ ВКЛЮЧЁН" if settings["enabled"] else "🛑 ВЫКЛЮЧЕН"
    phrases = "\n".join(f"  • {t}" for t in settings["replies"]) or "  (пока ни одной)"
    await m.answer(f"📊 <b>Статус:</b> {state}\n🔇 Мутов: {len(settings['mutes'])}\n\n✍️ <b>Фразы ({len(settings['replies'])}):</b>\n{phrases}", parse_mode="HTML")

# ---------- CALLBACKS (только создатель) ----------
@dp.callback_query(F.data == "back_main")
async def cb_back(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    await c.answer()
    await c.message.edit_text(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "add_hint")
async def cb_add(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    await c.answer()
    await c.message.answer("✍️ Напиши мне любую фразу обычным сообщением — она сразу попадёт в ответы собеседникам!")

@dp.callback_query(F.data == "toggle")
async def cb_toggle(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    settings["enabled"] = not settings["enabled"]
    save_settings()
    state = "включён ✅" if settings["enabled"] else "выключен 🛑"
    await c.answer(f"Автоответчик {state}")
    await c.message.edit_text(MENU_TEXT, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "list_phrases")
async def cb_list(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    await c.answer()
    if not settings["replies"]:
        await c.message.answer("📝 Список пуст.")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await c.message.answer(f"📝 <b>Фразы ({len(settings['replies'])}):</b>\n\n{lines}", parse_mode="HTML")

@dp.callback_query(F.data == "greet_hint")
async def cb_greet(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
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
            description="Твои звёзды помогают боту жить на Render 🚀",
            payload="donate",
            currency="XTR",
            prices=[LabeledPrice(label="Поддержка", amount=25)],
        )
    except Exception:
        logging.exception("Не удалось отправить счёт")

@dp.pre_checkout_query()
async def pre_checkout(q: types.PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def paid(m: types.Message):
    await m.answer("⭐ Спасибо за поддержку! 🚀")

# ---------- BUSINESS ----------
@dp.business_connection()
async def on_business_connection(conn: types.BusinessConnection):
    settings["conns"][conn.id] = {
        "name": (conn.user.first_name if conn.user else None) or "Создатель",
        "enabled": bool(conn.is_enabled),
        "date": conn.date.strftime("%d.%m.%Y %H:%M"),
    }
    save_settings()
    text = "🔌 Бот подключён как секретарь!" if conn.is_enabled else "🛑 Подключение отключено."
    try:
        await bot.send_message(chat_id=conn.user_chat_id, text=text, parse_mode="HTML")
    except Exception:
        logging.exception("Не удалось отправить уведомление")

@dp.business_message()
async def business_reply(m: types.Message):
    if is_owner(m) and m.text and m.text.startswith(".mute"):
        args = m.text.split()
        until = time.time() + 86400
        if len(args) > 1:
            mt = re.fullmatch(r"(\d+)([mhd])", args[1].lower())
            if mt:
                mult = {'m': 60, 'h': 3600, 'd': 86400}[mt.group(2)]
                until = time.time() + int(mt.group(1)) * mult
        settings["mutes"][mute_key(m.chat.id, "all")] = until
        save_settings()
        try:
            await bot.send_message(chat_id=m.chat.id, text="🔇 Мут включён.",
                                   business_connection_id=m.business_connection_id)
        except Exception:
            logging.exception("mute notify failed")
        return

    if not is_owner(m):
        if is_muted(m.chat.id, "all") or is_muted(m.chat.id, m.from_user.id):
            try:
                await bot.delete_message(chat_id=m.chat.id, message_id=m.message_id,
                                         business_connection_id=m.business_connection_id)
            except Exception:
                logging.exception("delete failed")
            return
        remember_user(m)
        if is_banned(m.from_user.id):
            return
        if settings["enabled"] and settings["replies"]:
            await send_typing(m.chat.id, m.business_connection_id)
            try:
                await bot.send_message(chat_id=m.chat.id, text=random.choice(settings["replies"]),
                                       business_connection_id=m.business_connection_id)
            except Exception:
                logging.exception("business reply failed")

# ---------- КОМАНДЫ С ТОЧКОЙ ----------
@dp.message(F.text.startswith(".mute"))
async def cmd_mute(m: types.Message):
    if not is_owner(m):
        return
    args = m.text.split()
    until = time.time() + 86400
    if len(args) > 1:
        mt = re.fullmatch(r"(\d+)([mhd])", args[1].lower())
        if mt:
            mult = {'m': 60, 'h': 3600, 'd': 86400}[mt.group(2)]
            until = time.time() + int(mt.group(1)) * mult
    target = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target = m.reply_to_message.from_user.id
    elif len(args) > 2 and args[-1].isdigit():
        target = int(args[-1])
    if not target:
        await m.answer("⚠️ Ответь на сообщение или укажи ID.")
        return
    if target == m.from_user.id:
        await m.answer("😎 Себя мутить нельзя.")
        return
    settings["mutes"][mute_key(m.chat.id, target)] = until
    save_settings()
    await m.answer(f"🔇 Собеседник {target} в муте.")

@dp.message(F.text.startswith(".unmute"))
async def cmd_unmute(m: types.Message):
    if not is_owner(m):
        return
    args = m.text.split()
    target = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target = m.reply_to_message.from_user.id
    elif len(args) > 1 and args[1].isdigit():
        target = int(args[1])
    if not target:
        await m.answer("⚠️ Ответь на сообщение или укажи ID.")
        return
    settings["mutes"].pop(mute_key(m.chat.id, target), None)
    save_settings()
    await m.answer("🔊 Размучен.")

@dp.message(F.text.startswith(".spam"))
async def cmd_spam(m: types.Message):
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3:
        await m.answer("Напиши: <code>.spam 3 текст</code>", parse_mode="HTML")
        return
    try:
        n = min(int(parts[1]), 10)
    except:
        n = 3
    for _ in range(n):
        await m.answer(parts[2])
        await asyncio.sleep(0.5)

@dp.message(F.text.startswith(".ls"))
async def cmd_ls(m: types.Message):
    txt = m.text[3:].strip()
    for word in txt.split():
        await m.answer(word)
        await asyncio.sleep(0.3)

@dp.message(F.text.startswith(".clone"))
async def cmd_clone(m: types.Message):
    cid = str(m.chat.id)
    state = settings["clone"].get(cid, False)
    settings["clone"][cid] = not state
    save_settings()
    await m.answer(f"🔄 Clone {'включён' if not state else 'выключен'}.")

@dp.message(F.text.startswith(".auto "))
async def cmd_auto(m: types.Message):
    if not is_owner(m):
        return
    settings["auto"] = m.text[6:].strip()
    save_settings()
    await m.answer("☎️ Глобальный автоответчик включён.")

@dp.message(F.text.startswith(".autochat "))
async def cmd_autochat(m: types.Message):
    if not is_owner(m):
        return
    settings["autochat"] = m.text[9:].strip()
    save_settings()
    await m.answer("☎️ Автоответчик для чата включён.")

@dp.message(F.text == ".autostop")
async def cmd_autostop(m: types.Message):
    if not is_owner(m):
        return
    settings.pop("auto", None)
    save_settings()
    await m.answer("❌ Автоответчик выключен.")

@dp.message(F.text == ".autochatstop")
async def cmd_autochatstop(m: types.Message):
    if not is_owner(m):
        return
    settings.pop("autochat", None)
    save_settings()
    await m.answer("❌ Автоответчик чата выключен.")

@dp.message(F.text.regex(r"^\.t(\d{1,2})\b"))
async def cmd_template(m: types.Message):
    mm = re.match(r"^\.t(\d{1,2})(?:\s+(.*))?$", m.text)
    if not mm:
        return
    num = int(mm.group(1))
    if num < 1 or num > 10:
        await m.answer("Номера шаблонов: от .t1 до .t10")
        return
    text = (mm.group(2) or "").strip()
    key = str(num)
    if text:
        settings["templates"][key] = text
        save_settings()
        await m.answer(f"💾 Шаблон .t{num} сохранён.")
    else:
        saved = settings["templates"].get(key)
        if saved:
            await m.answer(saved)
        else:
            await m.answer(f"Шаблон .t{num} пуст.")

@dp.message(F.text == ".tvies")
async def cmd_tvies(m: types.Message):
    if not settings["templates"]:
        await m.answer("Шаблонов пока нет.")
        return
    lines = [f".t{k} — {v}" for k, v in sorted(settings["templates"].items(), key=lambda x: int(x[0]))]
    await m.answer("📋 <b>Шаблоны:</b>\n\n" + "\n".join(lines), parse_mode="HTML")

@dp.message(F.text.in_({".fb", ".fi", ".fu", ".fst", ".fq", ".fm", ".fsp", ".f"}))
async def cmd_font(m: types.Message):
    key = m.text[1:]
    if key == 'f':
        await m.answer("🧹 Форматирование сброшено.")
        return
    if m.reply_to_message and m.reply_to_message.text:
        txt = m.reply_to_message.text
        if key == 'fb':
            await m.answer(f"<b>{txt}</b>", parse_mode="HTML")
        elif key == 'fi':
            await m.answer(f"<i>{txt}</i>", parse_mode="HTML")
        elif key == 'fm':
            await m.answer(f"<code>{txt}</code>", parse_mode="HTML")
        elif key == 'fu':
            await m.answer(f"<u>{txt}</u>", parse_mode="HTML")
        elif key == 'fst':
            await m.answer(f"<s>{txt}</s>", parse_mode="HTML")
        elif key == 'fq':
            await m.answer(f"<blockquote>{txt}</blockquote>", parse_mode="HTML")
        elif key == 'fsp':
            await m.answer(f"<tg-spoiler>{txt}</tg-spoiler>", parse_mode="HTML")
    else:
        await m.answer("Ответь на сообщение, чтобы применить формат.")

@dp.message(F.text.startswith(".rd "))
async def cmd_rd(m: types.Message):
    parts = m.text.split()
    if len(parts) >= 3 and parts[1].lstrip('-').isdigit() and parts[2].lstrip('-').isdigit():
        a, b = int(parts[1]), int(parts[2])
        await m.answer(f"🎲 {random.randint(min(a,b), max(a,b))}")
    else:
        await m.answer("Напиши: <code>.rd 1 100</code>", parse_mode="HTML")

@dp.message(F.text.startswith(".calc"))
async def cmd_calc(m: types.Message):
    expr = m.text[5:].strip().replace(",", ".").replace("x", "*").replace(":", "/")
    if not re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expr):
        await m.answer("🧮 Напиши: <code>.calc 2+2</code>", parse_mode="HTML")
        return
    try:
        res = eval(expr)
        await m.answer(f"🧮 <b>{expr} = {res}</b>", parse_mode="HTML")
    except Exception:
        await m.answer("❌ Ошибка в выражении.")

@dp.message(F.text == ".crush")
async def cmd_crush(m: types.Message):
    await m.answer("💘 Секретная команда активирована... но это секрет 😉")

@dp.message(F.text == ".info")
async def cmd_info(m: types.Message):
    target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    uid = str(target.id)
    u = settings["users"].get(uid, {"name": target.first_name, "count": 0})
    await m.answer(
        f"👤 <b>Инфо:</b>\nИмя: {target.full_name}\nID: <code>{target.id}</code>\n"
        f"Сообщений: {u.get('count', 0)}\nЗабанен: {'да' if int(uid) in settings['banned'] else 'нет'}",
        parse_mode="HTML",
    )

@dp.message(F.text.startswith(".word "))
async def cmd_word(m: types.Message):
    word = m.text[6:].strip().lower()
    if len(word) != 5 or not word.isalpha():
        await m.answer("🎮 Напиши слово из 5 букв: <code>.word клоун</code>", parse_mode="HTML")
        return
    await m.answer(f"🎮 Wordle начат со слова «{word.upper()}» (демо-режим).")

@dp.message(F.text == ".ttt")
async def cmd_ttt(m: types.Message):
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="⬜️", callback_data="ttt:0"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:1"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:2")],
        [types.InlineKeyboardButton(text="⬜️", callback_data="ttt:3"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:4"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:5")],
        [types.InlineKeyboardButton(text="⬜️", callback_data="ttt:6"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:7"),
         types.InlineKeyboardButton(text="⬜️", callback_data="ttt:8")],
    ])
    await m.answer("🎮 Крестики-нолики (демо):", reply_markup=kb)

@dp.message(F.text.startswith(".r "))
async def cmd_r_anim(m: types.Message):
    text = m.text[3:].strip()
    msg = await m.answer("▫️")
    for i in range(len(text) + 1):
        await msg.edit_text(text[:i] or "▫️")
        await asyncio.sleep(0.2)

@dp.message(F.text.startswith(".a "))
async def cmd_a_anim(m: types.Message):
    text = m.text[3:].strip()
    msg = await m.answer("▫️")
    for i in range(len(text) + 1):
        s = text[:i]
        await msg.edit_text(s.center(len(text)) if s else "▫️")
        await asyncio.sleep(0.2)

@dp.message(F.text.startswith(".g "))
async def cmd_g_anim(m: types.Message):
    text = m.text[3:].strip()
    msg = await m.answer("▫️")
    for i in range(len(text) + 1):
        await msg.edit_text(("🌊 " + text[:i]) if i else "▫️")
        await asyncio.sleep(0.2)

@dp.message(F.text == ".love")
async def cmd_love(m: types.Message):
    msg = await m.answer("❤️")
    for heart in ["🧡", "💛", "💚", "💙", "💜", "❤️"]:
        await asyncio.sleep(0.3)
        await msg.edit_text(heart)

@dp.message(F.text == ".secret")
async def cmd_secret(m: types.Message):
    await m.answer("🤫 Ты нашёл пасхалку! Держи секрет: <tg-spoiler>load keep — это просто имя бота 😉</tg-spoiler>", parse_mode="HTML")

@dp.message(F.text == ".time")
async def cmd_time(m: types.Message):
    now = datetime.now().strftime("%H:%M:%S")
    await m.answer(f"🕐 Сейчас {now}")

@dp.message(F.text == ".emoji")
async def cmd_emoji(m: types.Message):
    await m.answer(random.choice(["😀", "😎", "🤖", "🔥", "⭐", "🎉"]))

@dp.message(F.text.startswith(".dl "))
async def cmd_dl(m: types.Message):
    url = m.text[4:].strip()
    if not url.startswith("http"):
        await m.answer("🔗 Напиши: <code>.dl ссылка</code>", parse_mode="HTML")
        return
    await m.answer("⚠️ Скачивание с YouTube/TikTok/Instagram требует внешних API-ключей. В этой версии функция-заглушка.")

# ---------- AUTO REPLY ----------
@dp.message()
async def auto_reply(m: types.Message):
    if is_owner(m):
        if m.text and not m.text.startswith("."):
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

# ---------- КОМАНДЫ ДЛЯ МЕНЮ TELEGRAM ----------
async def setup_commands():
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Запустить бота"),
                BotCommand(command="myid", description="Мой ID"),
                BotCommand(command="help", description="Помощь"),
            ],
            scope=BotCommandScopeDefault(),
        )
    except Exception:
        logging.exception("set_my_commands default failed")

app = Flask(__name__)

@app.route("/")
def home():
    return "бот живой", 200

def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

async def main():
    await setup_commands()
    await dp.start_polling(bot)

if __name__ == "__main__":
    Thread(target=run_flask, daemon=True).start()
    asyncio.run(main())
