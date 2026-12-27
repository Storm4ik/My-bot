import asyncio, json, logging, os, random, re, time, hashlib, base64 as b64
from threading import Thread
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import LabeledPrice, ReplyKeyboardMarkup, KeyboardButton
from flask import Flask

TOKEN = os.getenv("BOT_TOKEN")
CREATOR_USERNAME = "Ghrfh4"
BOT_USERNAME = "Avtootvetchik_free_bot"

SET_FILE = "settings.json"
logging.basicConfig(level=logging.INFO)
START_TIME = time.time()
COOLDOWN_SECONDS = 30
OFFLINE_TIMEOUT = 5 * 60
ANIM_DELAY = 0.25

DEFAULT_SETTINGS = {
    "enabled": True,
    "replies": [],
    "profiles": {},
    "users": {},
    "banned": [],
    "conns": {},
    "mutes": {},
    "clone": {},
    "auto": {},
    "autochat": {},
    "hidden_groups": [],
    "last_messages": {},
    "cooldowns": {},
    "last_activity": 0,
    "deleted": {},
    "edited": {},
    "track_edits": True,
}

def load_settings():
    data = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        with open(SET_FILE, encoding="utf-8") as f:
            data.update(json.load(f))
    except (FileNotFoundError, ValueError):
        pass
    data.pop("greeting", None)
    old = "🌙 Хозяин сейчас не на связи. Твоё сообщение получено — отвечу позже!"
    if old in data.get("replies", []):
        data["replies"] = [r for r in data["replies"] if r != old]
    return data

def save_settings():
    with open(SET_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)

settings = load_settings()
bot = Bot(token=TOKEN)
dp = Dispatcher()

def is_owner(m) -> bool:
    return (m.from_user.username or "").lower() == CREATOR_USERNAME.lower()

def owner_cb(c: types.CallbackQuery) -> bool:
    return (c.from_user.username or "").lower() == CREATOR_USERNAME.lower()

def find_admin_id():
    for uid, u in settings["users"].items():
        if (u.get("username", "") or "").lower() == CREATOR_USERNAME.lower():
            return int(uid)
    return None

def secretary_connected() -> bool:
    return bool(settings.get("conns"))

def get_profile(uid) -> dict:
    key = str(uid)
    p = settings["profiles"].get(key)
    if not p:
        p = {"enabled": True, "replies": []}
        settings["profiles"][key] = p
    return p

def can_reply(uid) -> bool:
    now = time.time()
    key = str(uid)
    last = settings["cooldowns"].get(key, 0)
    if now - last < COOLDOWN_SECONDS:
        return False
    settings["cooldowns"][key] = now
    save_settings()
    return True

def touch_activity():
    settings["last_activity"] = time.time()
    save_settings()

def is_offline() -> bool:
    last = settings.get("last_activity", 0)
    if not last:
        return True
    return (time.time() - last) >= OFFLINE_TIMEOUT

async def send_typing(chat_id, conn_id=None):
    try:
        await bot.send_chat_action(chat_id=chat_id, action="typing", business_connection_id=conn_id)
    except Exception:
        pass

async def try_delete(m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

async def try_edit(m: types.Message, text: str, parse_mode=None):
    try:
        await m.edit_text(text, parse_mode=parse_mode)
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after)
        try:
            await m.edit_text(text, parse_mode=parse_mode)
        except Exception:
            pass
    except Exception:
        await try_delete(m)
        await m.answer(text, parse_mode=parse_mode)

async def biz_edit(m: types.Message, text: str, parse_mode=None):
    try:
        await bot.edit_message_text(
            text=text,
            chat_id=m.chat.id,
            message_id=m.message_id,
            business_connection_id=m.business_connection_id,
            parse_mode=parse_mode,
        )
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after)
        try:
            await bot.edit_message_text(
                text=text,
                chat_id=m.chat.id,
                message_id=m.message_id,
                business_connection_id=m.business_connection_id,
                parse_mode=parse_mode,
            )
        except Exception:
            pass
    except Exception:
        logging.exception("biz_edit failed")

async def biz_animate(m: types.Message, frames, delay: float = ANIM_DELAY):
    for i, frame in enumerate(frames):
        if i == 0 or i % 3 == 0:
            await send_typing(m.chat.id, m.business_connection_id)
        await biz_edit(m, frame)
        await asyncio.sleep(delay)

def remember_user(m):
    uid = str(m.from_user.id)
    u = settings["users"].get(uid, {"name": m.from_user.first_name})
    u["name"] = m.from_user.first_name
    u["username"] = m.from_user.username or ""
    settings["users"][uid] = u
    save_settings()

def is_banned(uid) -> bool:
    return int(uid) in settings["banned"]

FMT_TAGS = {
    "bold": ("<b>", "</b>"),
    "italic": ("<i>", "</i>"),
    "mono": ("<code>", "</code>"),
    "underline": ("<u>", "</u>"),
    "strike": ("<s>", "</s>"),
    "quote": ("<blockquote>", "</blockquote>"),
    "spoiler": ("<tg-spoiler>", "</tg-spoiler>"),
    "fb": ("<b>", "</b>"),
    "fi": ("<i>", "</i>"),
    "fm": ("<code>", "</code>"),
    "fu": ("<u>", "</u>"),
    "fst": ("<s>", "</s>"),
    "fq": ("<blockquote>", "</blockquote>"),
    "fsp": ("<tg-spoiler>", "</tg-spoiler>"),
}

def parse_formats(text: str) -> str:
    pattern = re.compile(r"\.(\w+)\s+([^\.]+?)(?=\s*\.\w+\s+|$)")
    parts = []
    for m in pattern.finditer(text):
        cmd, content = m.group(1).lower(), m.group(2).strip()
        if cmd in FMT_TAGS:
            o, c = FMT_TAGS[cmd]
            parts.append(f"{o}{content}{c}")
        else:
            parts.append(content)
    return " ".join(parts) if parts else text

GROUPS = {
    "base": {
        "title": "👤 Базовые",
        "items": [
            ("/start", "Запустить бота и открыть меню", "/start"),
            ("/menu", "Открыть главное меню", "/menu"),
            ("/help", "Показать список всех команд", "/help"),
            ("/myid", "Показать твой Telegram ID", "/myid"),
            ("/status", "Показать статус подключения бота", "/status"),
            ("/connect", "Инструкция как подключить секретаря", "/connect"),
            ("/list", "Показать автоответы", "/list"),
            ("/del N", "Удалить автоответ по номеру", "/del 2"),
            ("/clear", "Удалить все автоответы", "/clear"),
            ("/on", "Включить автоответчик", "/on"),
            ("/off", "Выключить автоответчик", "/off"),
        ],
    },
    "text": {
        "title": "🤖 Текст и сообщения",
        "items": [
            (".spam N текст", "Отправить текст N раз", ".spam 3 Привет"),
            (".ls текст", "Написать по одному слову", ".ls Привет мир"),
            (".clone", "Повторять слова собеседника", ".clone"),
            (".rev текст", "Перевернуть текст задом наперёд", ".rev Привет"),
            (".up текст", "Перевести текст в ВЕРХНИЙ регистр", ".up привет"),
            (".low текст", "Перевести текст в нижний регистр", ".low ПРИВЕТ"),
            (".cap текст", "Сделать каждое слово с заглавной", ".cap привет мир"),
            (".mock текст", "Чередовать регистр букв", ".mock Привет"),
            (".len текст", "Показать длину текста", ".len Привет"),
            (".hash текст", "Показать md5-хеш текста", ".hash Привет"),
            (".base64 текст", "Закодировать текст в base64", ".base64 Привет"),
            (".unbase64 текст", "Раскодировать текст из base64", ".unbase64 ..."),
        ],
    },
    "format": {
        "title": "🎨 Форматирование",
        "items": [
            (".bold текст", "Сделать текст жирным", ".bold Привет"),
            (".italic текст", "Сделать текст курсивом", ".italic Привет"),
            (".mono текст", "Сделать текст моноширинным", ".mono Привет"),
            (".underline текст", "Сделать текст подчёркнутым", ".underline Привет"),
            (".strike текст", "Сделать текст зачёркнутым", ".strike Привет"),
            (".quote текст", "Оформить текст как цитату", ".quote Привет"),
            (".spoiler текст", "Скрыть текст под спойлер", ".spoiler секрет"),
            (".fb", "Сделать текст жирным (ответом)", ".fb"),
            (".fi", "Сделать текст курсивом (ответом)", ".fi"),
            (".fu", "Сделать текст подчёркнутым (ответом)", ".fu"),
            (".fst", "Сделать текст зачёркнутым (ответом)", ".fst"),
            (".fq", "Оформить текст как цитату (ответом)", ".fq"),
            (".fm", "Сделать текст моноширинным (ответом)", ".fm"),
            (".fsp", "Скрыть текст под спойлер (ответом)", ".fsp"),
            (".f", "Сбросить форматирование", ".f"),
        ],
    },
    "games": {
        "title": "🎮 Игры",
        "items": [
            (".word слово", "Начать Wordle из 5 букв", ".word клоун"),
            (".ttt", "Начать крестики-нолики", ".ttt"),
            (".roll", "Бросить кубик 1–6", ".roll"),
            (".dice N", "Бросить кубик с N гранями", ".dice 20"),
            (".coin", "Подбросить монетку", ".coin"),
        ],
    },
    "anim": {
        "title": "🎬 Анимации",
        "items": [
            (".r текст", "Анимация печати слева направо", ".r Привет"),
            (".a текст", "Анимация печати с двух концов", ".a Привет"),
            (".g текст", "Анимация волны", ".g Привет"),
            (".love", "Анимация сердечек", ".love"),
            (".secret", "Секретная пасхалка", ".secret"),
            (".time", "Показать текущее время", ".time"),
            (".emoji", "Показать случайный эмодзи", ".emoji"),
        ],
    },
    "other": {
        "title": "🧮 Прочее",
        "items": [
            (".rd от до", "Случайное число в диапазоне", ".rd 1 100"),
            (".rand", "Случайное число от 1 до 100", ".rand"),
            (".pick a b c", "Выбрать случайное из списка", ".pick чай кофе"),
            (".calc выражение", "Посчитать математическое выражение", ".calc 2+2"),
            (".info", "Показать информацию о собеседнике", ".info"),
            (".id", "Показать ID собеседника", ".id"),
            (".ping", "Проверить отклик бота", ".ping"),
            (".uptime", "Показать время работы бота", ".uptime"),
            (".quote", "Показать случайную цитату", ".quote"),
            (".joke", "Показать случайную шутку", ".joke"),
            (".fact", "Показать случайный факт", ".fact"),
            (".crush", "Секретная команда", ".crush"),
        ],
    },
}

ADMIN_COMMANDS_TEXT = (
    "🛡 <b>Админ-команды</b>\n\n"
    "/admin — админ-панель\n"
    "/users — список пользователей\n"
    "/ban ID — забанить\n"
    "/unban ID — разбанить\n"
    "/conns — подключения Business\n"
    ".mute — замутить собеседника\n"
    ".unmute — размутить\n"
    ".auto текст — глобальный автоответ\n"
    ".autochat текст — автоответ чата\n"
    ".autostop — выкл автоответ\n"
    ".autochatstop — выкл автоответ чата"
)

def commands_text(is_owner_user: bool) -> str:
    hidden = settings.get("hidden_groups", [])
    parts = ["📋 <b>Все команды</b>\n"]

    for key, g in GROUPS.items():
        if key in hidden:
            parts.append(f"\n<b>{g['title']}</b> — <i>скрыто</i>")
            continue

        block_lines = []
        for cmd, desc, ex in g["items"]:
            block_lines.append(f"<b>{cmd}</b> — {desc}\nПример: <code>{ex}</code>")

        block = "\n\n".join(block_lines)
        parts.append(
            f"\n<b>{g['title']}</b>\n"
            f"<blockquote expandable>{block}</blockquote>"
        )

    return "\n".join(parts)

def commands_kb(is_owner_user: bool) -> types.InlineKeyboardMarkup:
    hidden = settings.get("hidden_groups", [])
    rows = []
    for key, g in GROUPS.items():
        arrow = "▸" if key in hidden else "▾"
        rows.append([types.InlineKeyboardButton(
            text=f"{arrow} {g['title']}",
            callback_data=f"grp:{key}"
        )])
    return types.InlineKeyboardMarkup(inline_keyboard=rows)

def bottom_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏠 Домой"), KeyboardButton(text="⬅️ Назад")],
            [KeyboardButton(text="📋 Команды"), KeyboardButton(text="⭐ Донат")],
        ],
        resize_keyboard=True
    )

def menu_text() -> str:
    state = "✅ Автоответчик включён" if settings["enabled"] else "🛑 Автоответчик выключен"
    conn = "✅ Секретарь подключён" if secretary_connected() else "⚠️ Секретарь не подключён"
    status = "🌙 Ты офлайн" if is_offline() else "🟢 Ты онлайн"
    return f"⚙️ <b>Меню</b>\n\n{state}\n{conn}\n{status}\n\nНастройки — в кнопках ниже 👇"

def main_inline():
    track = "🟢" if settings.get("track_edits", True) else "🔴"
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="✍️ Добавить автоответ", callback_data="add_hint")],
        [types.InlineKeyboardButton(
            text="🟢 ON" if settings["enabled"] else "🔴 OFF",
            callback_data="toggle")],
        [types.InlineKeyboardButton(text="📝 Список автоответов", callback_data="list_phrases")],
        [types.InlineKeyboardButton(
            text=f"🗑 Удалённые/изменённые {track}",
            callback_data="toggle_track")],
        [types.InlineKeyboardButton(text="📋 Все команды", callback_data="commands")],
        [types.InlineKeyboardButton(text="⭐ Поддержать проект", callback_data="donate")],
    ])

START_TEXT = (
    "Доброе утро, {name}! 🌶️\n\n"
    "ИИ-помощник прямо в чатах.\n"
    "Присылаю вам удалённые или изменённые сообщения.\n"
    "Сохраняю исчезающие фото, голосовые и видео."
)

def admin_panel_text():
    if not settings["users"]:
        users_block = "👥 Пока никто не заходил в бота."
    else:
        lines = []
        for uid, u in settings["users"].items():
            ban = " 🚫" if int(uid) in settings["banned"] else ""
            uname = f" (@{u.get('username')})" if u.get("username") else ""
            lines.append(f"• {u['name']}{uname} — ID <code>{uid}</code>{ban}")
        users_block = "👥 <b>Пользователи:</b>\n" + "\n".join(lines)

    if not settings["conns"]:
        conns_block = "🔌 Секретарь: никто не подключил."
    else:
        lines = []
        for cid, c in settings["conns"].items():
            state = "✅" if c["enabled"] else "🛑"
            lines.append(f"• {state} {c['name']} — с {c['date']}")
        conns_block = "🔌 <b>Подключили как секретаря:</b>\n" + "\n".join(lines)

    return (
        "🛡 <b>Админ-панель</b>\n\n"
        f"{users_block}\n\n"
        f"{conns_block}\n\n"
        "Команды:\n"
        "/ban ID — забанить\n"
        "/unban ID — разбанить\n"
        "/users — обновить"
    )

def connect_instruction_text() -> str:
    return (
        "⚠️ <b>Ошибка: бот не подключён как секретарь</b>\n\n"
        "Без подключения бот не видит твои личные чаты и не может отвечать от твоего имени.\n\n"
        "<b>Как подключить:</b>\n"
        "1. Открой <b>Telegram → Настройки → Автоматизация чатов</b>\n"
        "2. Нажми <b>Подключить бота</b>\n"
        "3. Вставь username бота (нажми на текст — скопируется):\n\n"
        f"<code>@{BOT_USERNAME}</code>\n\n"
        "4. Подтверди подключение и выбери, какие чаты обслуживать.\n\n"
        "✅ После подключения бот начнёт видеть входящие сообщения и правки от собеседников."
    )

@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    if is_owner(m):
        touch_activity()
        await send_typing(m.chat.id)
        try:
            with open("start.jpg", "rb") as f:
                await m.answer_photo(f)
        except Exception:
            pass
        await m.answer(START_TEXT.format(name=m.from_user.first_name),
                       parse_mode="HTML", reply_markup=main_inline())
        return
    remember_user(m)
    if is_banned(m.from_user.id):
        return
    if not secretary_connected():
        await send_typing(m.chat.id)
        await m.answer(connect_instruction_text(), parse_mode="HTML")
        return
    p = get_profile(m.from_user.id)
    if p["enabled"] and p["replies"]:
        if can_reply(m.from_user.id):
            await send_typing(m.chat.id)
            await m.answer(random.choice(p["replies"]))

@dp.message(Command("menu"))
async def cmd_menu(m: types.Message):
    if is_owner(m):
        touch_activity()
        await send_typing(m.chat.id)
        await m.answer(menu_text(), parse_mode="HTML", reply_markup=main_inline())
    else:
        if not secretary_connected():
            await send_typing(m.chat.id)
            await m.answer(connect_instruction_text(), parse_mode="HTML")
            return
        await send_typing(m.chat.id)
        await m.answer(menu_text(), parse_mode="HTML")

@dp.message(Command("admin"))
async def cmd_admin(m: types.Message):
    if not is_owner(m):
        return
    await send_typing(m.chat.id)
    await m.answer(admin_panel_text(), parse_mode="HTML")

@dp.message(Command("admin_help"))
async def cmd_admin_help(m: types.Message):
    if not is_owner(m):
        return
    await send_typing(m.chat.id)
    await m.answer(ADMIN_COMMANDS_TEXT, parse_mode="HTML")

@dp.message(Command("help"))
async def cmd_help(m: types.Message):
    if not secretary_connected() and not is_owner(m):
        await send_typing(m.chat.id)
        await m.answer(connect_instruction_text(), parse_mode="HTML")
        return
    await send_typing(m.chat.id)
    await m.answer(commands_text(is_owner(m)), parse_mode="HTML",
                   reply_markup=commands_kb(is_owner(m)))

@dp.message(Command("myid"))
async def cmd_myid(m: types.Message):
    await send_typing(m.chat.id)
    await m.answer(f"🪪 Твой ID: <code>{m.from_user.id}</code>", parse_mode="HTML")

@dp.message(Command("status"))
async def cmd_status(m: types.Message):
    if not secretary_connected() and not is_owner(m):
        await send_typing(m.chat.id)
        await m.answer(connect_instruction_text(), parse_mode="HTML")
        return
    if is_owner(m):
        state = "✅ ВКЛЮЧЁН" if settings["enabled"] else "🛑 ВЫКЛЮЧЕН"
        base = f"📊 Автоответчик: {state}\n📝 Автоответов: {len(settings['replies'])}\n"
        base += "🌙 Ты офлайн" if is_offline() else "🟢 Ты онлайн"
        base += "\n"
    else:
        p = get_profile(m.from_user.id)
        state = "✅ ВКЛЮЧЁН" if p["enabled"] else "🛑 ВЫКЛЮЧЕН"
        base = f"📊 Твой автоответчик: {state}\n📝 Твоих автоответов: {len(p['replies'])}\n"
    if secretary_connected():
        base += f"🔌 Секретарь: ✅ подключён ({len(settings['conns'])})"
        await send_typing(m.chat.id)
        await m.answer(base, parse_mode="HTML")
    else:
        await send_typing(m.chat.id)
        await m.answer(base + "\n\n" + connect_instruction_text(), parse_mode="HTML")

@dp.message(Command("connect"))
async def cmd_connect(m: types.Message):
    await send_typing(m.chat.id)
    if secretary_connected():
        lines = []
        for cid, c in settings["conns"].items():
            state = "✅ активен" if c["enabled"] else "🛑 отключён"
            lines.append(f"• {c['name']} — {state} (с {c['date']})")
        await m.answer("🔌 <b>Секретарь подключён:</b>\n\n" + "\n".join(lines), parse_mode="HTML")
        return
    await m.answer(connect_instruction_text(), parse_mode="HTML")

@dp.message(Command("users"))
async def cmd_users(m: types.Message):
    if not is_owner(m):
        return
    await send_typing(m.chat.id)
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
        await m.answer(f"🚫 Заблокировал ID {uid}")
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
    await send_typing(m.chat.id)
    await m.answer(admin_panel_text(), parse_mode="HTML")

@dp.message(Command("list"))
async def cmd_list(m: types.Message):
    if is_owner(m):
        replies = settings["replies"]
    else:
        replies = get_profile(m.from_user.id)["replies"]
    if not replies:
        await m.answer("📝 Автоответов пока нет. Напиши фразу — она добавится.")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(replies, 1))
    await m.answer(
        f"📝 <b>Автоответы ({len(replies)}):</b>\n\n{lines}\n\n"
        "🗑 Удалить: /del номер · 🧹 Очистить: /clear",
        parse_mode="HTML",
    )

@dp.message(Command("del"))
async def cmd_del(m: types.Message, command: CommandObject):
    if not command.args or not command.args.strip().isdigit():
        await m.answer("🗑 Напиши так: <code>/del 2</code>", parse_mode="HTML")
        return
    idx = int(command.args.strip()) - 1
    if is_owner(m):
        replies = settings["replies"]
    else:
        replies = get_profile(m.from_user.id)["replies"]
    if 0 <= idx < len(replies):
        removed = replies.pop(idx)
        save_settings()
        await m.answer(f"🗑 Удалил автоответ №{idx+1}:\n«{removed}»\n\nОсталось: {len(replies)}")
    else:
        await m.answer(f"❌ Нет автоответа с номером {idx + 1}.")

@dp.message(Command("clear"))
async def cmd_clear(m: types.Message):
    if is_owner(m):
        count = len(settings["replies"])
        settings["replies"] = []
    else:
        p = get_profile(m.from_user.id)
        count = len(p["replies"])
        p["replies"] = []
    save_settings()
    await m.answer(f"🧹 Удалил все автоответы ({count} шт.).")

@dp.message(Command("on"))
async def cmd_on(m: types.Message):
    if is_owner(m):
        settings["enabled"] = True
        touch_activity()
    else:
        get_profile(m.from_user.id)["enabled"] = True
    save_settings()
    await m.answer("✅ Автоответчик включён!")

@dp.message(Command("off"))
async def cmd_off(m: types.Message):
    if is_owner(m):
        settings["enabled"] = False
    else:
        get_profile(m.from_user.id)["enabled"] = False
    save_settings()
    await m.answer("🛑 Автоответчик выключен.")

@dp.message(F.text == "🏠 Домой")
async def kb_home(m: types.Message):
    if is_owner(m):
        touch_activity()
    await send_typing(m.chat.id)
    if is_owner(m):
        await m.answer(menu_text(), parse_mode="HTML", reply_markup=main_inline())
    else:
        await m.answer(menu_text(), parse_mode="HTML")

@dp.message(F.text == "⬅️ Назад")
async def kb_back(m: types.Message):
    if is_owner(m):
        touch_activity()
    await send_typing(m.chat.id)
    if is_owner(m):
        await m.answer(menu_text(), parse_mode="HTML", reply_markup=main_inline())
    else:
        await m.answer(menu_text(), parse_mode="HTML")

@dp.message(F.text == "📋 Команды")
async def kb_commands(m: types.Message):
    if not secretary_connected() and not is_owner(m):
        await send_typing(m.chat.id)
        await m.answer(connect_instruction_text(), parse_mode="HTML")
        return
    await send_typing(m.chat.id)
    await m.answer(commands_text(is_owner(m)), parse_mode="HTML",
                   reply_markup=commands_kb(is_owner(m)))

@dp.message(F.text == "⭐ Донат")
async def kb_donate(m: types.Message):
    try:
        await bot.send_invoice(
            chat_id=m.from_user.id,
            title="Поддержать проект",
            description="Ваша поддержка помогает нам развиваться",
            payload="donate",
            currency="XTR",
            prices=[LabeledPrice(label="Поддержка", amount=25)],
        )
    except Exception:
        logging.exception("Не удалось отправить счёт")

@dp.callback_query(F.data == "back_main")
async def cb_back(c: types.CallbackQuery):
    await c.answer()
    await c.message.edit_text(menu_text(), parse_mode="HTML", reply_markup=main_inline())

@dp.callback_query(F.data == "toggle")
async def cb_toggle(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    settings["enabled"] = not settings["enabled"]
    save_settings()
    state = "включён ✅" if settings["enabled"] else "выключен 🛑"
    await c.answer(f"Автоответчик {state}")
    await c.message.edit_text(menu_text(), parse_mode="HTML", reply_markup=main_inline())

@dp.callback_query(F.data == "toggle_track")
async def cb_toggle_track(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    settings["track_edits"] = not settings.get("track_edits", True)
    save_settings()
    state = "включены ✅" if settings["track_edits"] else "выключены 🛑"
    await c.answer(f"Уведомления {state}")
    await c.message.edit_text(menu_text(), parse_mode="HTML", reply_markup=main_inline())

@dp.callback_query(F.data == "add_hint")
async def cb_add(c: types.CallbackQuery):
    if not owner_cb(c):
        await c.answer("⛔ Только для создателя", show_alert=True)
        return
    await c.answer()
    await c.message.answer("✍️ Напиши фразу — она станет автоответом для собеседников.")

@dp.callback_query(F.data == "list_phrases")
async def cb_list(c: types.CallbackQuery):
    await c.answer()
    if not settings["replies"]:
        await c.message.answer("📝 Автоответов пока нет.")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await c.message.answer(
        f"📝 <b>Автоответы ({len(settings['replies'])}):</b>\n\n{lines}\n\n"
        "🗑 Удалить: /del номер · 🧹 Очистить: /clear",
        parse_mode="HTML",
    )

@dp.callback_query(F.data == "commands")
async def cb_commands(c: types.CallbackQuery):
    await c.answer()
    await c.message.answer(commands_text(is_owner(c)), parse_mode="HTML",
                           reply_markup=commands_kb(is_owner(c)))

@dp.callback_query(F.data.startswith("grp:"))
async def cb_group_toggle(c: types.CallbackQuery):
    key = c.data.split(":", 1)[1]
    hidden = settings.setdefault("hidden_groups", [])
    if key in hidden:
        hidden.remove(key)
    else:
        hidden.append(key)
    save_settings()
    await c.answer("Группа скрыта" if key in hidden else "Группа показана")
    await c.message.edit_text(commands_text(is_owner(c)), parse_mode="HTML",
                              reply_markup=commands_kb(is_owner(c)))

@dp.callback_query(F.data == "donate")
async def cb_donate(c: types.CallbackQuery):
    await c.answer()
    try:
        await bot.send_invoice(
            chat_id=c.from_user.id,
            title="Поддержать проект",
            description="Ваша поддержка помогает нам развиваться",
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
    chat_key = f"biz:{m.chat.id}:{m.message_id}"
    settings.setdefault("last_messages", {})[chat_key] = m.text or ""
    save_settings()

    if is_owner(m):
        touch_activity()

    if is_owner(m) and m.text and m.text.startswith("."):
        text = m.text.strip()

        if re.match(r"^\.(bold|italic|mono|underline|strike|quote|spoiler|fb|fi|fm|fu|fst|fq|fsp)\b", text):
            result = parse_formats(text)
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, result, parse_mode="HTML")
            return

        if text.startswith(".mute"):
            args = text.split()
            until = time.time() + 86400
            if len(args) > 1:
                mt = re.fullmatch(r"(\d+)([mhd])", args[1].lower())
                if mt:
                    mult = {'m': 60, 'h': 3600, 'd': 86400}[mt.group(2)]
                    until = time.time() + int(mt.group(1)) * mult
            settings["mutes"][f"{m.chat.id}:all"] = until
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "Ты изменил(а): .mute\nБот удаляет следующие сообщения.")
            return

        if text == ".unmute":
            settings["mutes"].pop(f"{m.chat.id}:all", None)
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "Ты изменил(а): .unmute\nУдаление сообщений отменено.")
            return

        if text == ".emoji":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, random.choice(["😀", "😎", "🤖", "🔥", "⭐", "🎉"]))
            return

        if text.startswith(".rev "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, text[5:][::-1])
            return

        if text.startswith(".up "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, text[4:].upper())
            return

        if text.startswith(".low "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, text[5:].lower())
            return

        if text.startswith(".cap "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, text[5:].title())
            return

        if text.startswith(".mock "):
            t = text[6:]
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "".join(c.upper() if i % 2 else c.lower() for i, c in enumerate(t)))
            return

        if text.startswith(".len "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, f"Длина: {len(text[5:])}")
            return

        if text.startswith(".hash "):
            t = text[6:]
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, f"md5: {hashlib.md5(t.encode()).hexdigest()}")
            return

        if text.startswith(".base64 "):
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, b64.b64encode(text[8:].encode()).decode())
            return

        if text.startswith(".unbase64 "):
            await send_typing(m.chat.id, m.business_connection_id)
            try:
                await biz_edit(m, b64.b64decode(text[10:].strip()).decode())
            except Exception:
                await biz_edit(m, "Не удалось декодировать")
            return

        if text.startswith(".rd "):
            parts = text.split()
            await send_typing(m.chat.id, m.business_connection_id)
            if len(parts) >= 3 and parts[1].lstrip('-').isdigit() and parts[2].lstrip('-').isdigit():
                a, b = int(parts[1]), int(parts[2])
                await biz_edit(m, str(random.randint(min(a, b), max(a, b))))
            else:
                await biz_edit(m, "Напиши: .rd 1 100")
            return

        if text == ".rand":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, str(random.randint(1, 100)))
            return

        if text.startswith(".pick "):
            items = text[6:].strip().split()
            await send_typing(m.chat.id, m.business_connection_id)
            if len(items) < 2:
                await biz_edit(m, "Напиши: .pick чай кофе")
                return
            await biz_edit(m, random.choice(items))
            return

        if text.startswith(".calc"):
            expr = text[5:].strip().replace(",", ".").replace("x", "*").replace(":", "/")
            await send_typing(m.chat.id, m.business_connection_id)
            if not re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expr):
                await biz_edit(m, "Напиши: .calc 2+2")
                return
            try:
                res = eval(expr)
                await biz_edit(m, f"{expr} = {res}")
            except Exception:
                await biz_edit(m, "Ошибка в выражении")
            return

        if text == ".roll":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, str(random.randint(1, 6)))
            return

        if text.startswith(".dice"):
            parts = text.split()
            n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 6
            n = max(2, min(n, 1000))
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, str(random.randint(1, n)))
            return

        if text == ".coin":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, random.choice(["Орёл", "Решка"]))
            return

        if text == ".ping":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "Pong!")
            return

        if text == ".uptime":
            uptime = int(time.time() - START_TIME)
            h, rem = divmod(uptime, 3600)
            mnt, sec = divmod(rem, 60)
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, f"Uptime: {h}ч {mnt}м {sec}с")
            return

        if text == ".id":
            target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, f"ID: {target.id}")
            return

        if text == ".quote":
            quotes = [
                "Лучше один раз сделать, чем сто раз подумать.",
                "Не откладывай на завтра то, что можно сделать сегодня.",
                "Кто ищет — тот всегда найдёт.",
                "Всё гениальное просто.",
                "Семь раз отмерь — один раз отрежь.",
            ]
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, random.choice(quotes))
            return

        if text == ".joke":
            jokes = [
                "— Как дела?\n— Как в сказке: чем дальше, тем страшнее 😂",
                "Программист — это тот, кто решает проблему, о которой вы не знали, способом, который вы не понимаете.",
                "— Ты почему опоздал?\n— Проснулся, а там уже утро.",
                "Купил книгу «Как стать миллионером». Прочитал. Теперь должен 500 рублей.",
            ]
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, random.choice(jokes))
            return

        if text == ".fact":
            facts = [
                "Мёд никогда не портится — даже через тысячи лет.",
                "У осьминога три сердца и голубая кровь.",
                "Бананы радиоактивны (совсем чуть-чуть).",
                "Венера вращается в обратную сторону по сравнению с Землёй.",
                "Кофе помогает проснуться не столько из-за кофеина, сколько из-за ожидания.",
            ]
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, random.choice(facts))
            return

        if text == ".time":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, datetime.now().strftime("%H:%M:%S"))
            return

        if text.startswith(".r "):
            t = text[3:].strip()
            frames = [t[:i] for i in range(1, len(t) + 1)]
            await biz_animate(m, frames)
            return

        if text.startswith(".a "):
            t = text[3:].strip()
            frames = [t[:i].center(len(t)) for i in range(1, len(t) + 1)]
            await biz_animate(m, frames)
            return

        if text.startswith(".g "):
            t = text[3:].strip()
            frames = ["🌊 " + t[:i] for i in range(1, len(t) + 1)]
            await biz_animate(m, frames)
            return

        if text == ".love":
            frames = ["❤️", "🧡", "💛", "💚", "💙", "💜", "❤️"]
            await biz_animate(m, frames, delay=0.3)
            return

        if text.startswith(".spam"):
            parts = text.split(maxsplit=2)
            if len(parts) >= 3:
                try:
                    n = min(int(parts[1]), 10)
                except:
                    n = 3
                await send_typing(m.chat.id, m.business_connection_id)
                for _ in range(n):
                    await bot.send_message(
                        chat_id=m.chat.id,
                        text=parts[2],
                        business_connection_id=m.business_connection_id,
                    )
                    await asyncio.sleep(0.5)
            return

        if text.startswith(".ls "):
            await send_typing(m.chat.id, m.business_connection_id)
            for word in text[4:].strip().split():
                await bot.send_message(
                    chat_id=m.chat.id,
                    text=word,
                    business_connection_id=m.business_connection_id,
                )
                await asyncio.sleep(0.3)
            return

        if text == ".clone":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "🔄 Clone включён")
            return

        if text.startswith(".word "):
            word = text[6:].strip().lower()
            await send_typing(m.chat.id, m.business_connection_id)
            if len(word) != 5 or not word.isalpha():
                await biz_edit(m, "Напиши слово из 5 букв: .word клоун")
            else:
                await biz_edit(m, f"Wordle начат: {word.upper()}")
            return

        if text == ".ttt":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "🎮 Крестики-нолики (демо)")
            return

        if text == ".info":
            target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, f"👤 {target.full_name}\nID: {target.id}")
            return

        if text == ".crush":
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "💘 Секретная команда 😉")
            return

        if text.startswith(".auto "):
            settings["auto"] = text[6:].strip()
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "☎️ Глобальный автоответчик включён")
            return

        if text.startswith(".autochat "):
            settings["autochat"] = text[9:].strip()
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "☎️ Автоответчик чата включён")
            return

        if text == ".autostop":
            settings.pop("auto", None)
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "❌ Автоответчик выключен")
            return

        if text == ".autochatstop":
            settings.pop("autochat", None)
            save_settings()
            await send_typing(m.chat.id, m.business_connection_id)
            await biz_edit(m, "❌ Автоответчик чата выключен")
            return

        return

    if not is_owner(m):
        if settings["mutes"].get(f"{m.chat.id}:all"):
            try:
                await bot.delete_message(
                    chat_id=m.chat.id,
                    message_id=m.message_id,
                    business_connection_id=m.business_connection_id,
                )
            except Exception:
                logging.exception("delete failed")
            return
        remember_user(m)
        if is_banned(m.from_user.id):
            return
        settings.setdefault("deleted", {}).setdefault(str(m.chat.id), []).append(m.text or "")
        save_settings()
        if settings["enabled"] and settings["replies"] and is_offline():
            if not can_reply(m.from_user.id):
                return
            await send_typing(m.chat.id, m.business_connection_id)
            try:
                await bot.send_message(
                    chat_id=m.chat.id,
                    text=random.choice(settings["replies"]),
                    business_connection_id=m.business_connection_id,
                )
            except Exception:
                logging.exception("business reply failed")

@dp.edited_business_message()
async def on_edited_business(m: types.Message):
    if not settings.get("track_edits", True):
        return
    admin_id = find_admin_id()
    if not admin_id:
        return
    if m.from_user.id == admin_id:
        return

    chat_key = f"biz:{m.chat.id}:{m.message_id}"
    last = settings.setdefault("last_messages", {})
    old_text = last.get(chat_key, "—")
    new_text = m.text or m.caption or ""
    last[chat_key] = new_text
    save_settings()

    name = m.from_user.first_name or "Собеседник"
    uname = f"(@{m.from_user.username})" if m.from_user.username else ""

    text = (
        f"<b>{name}{uname} изменил(а) сообщение</b>\n\n"
        f"<b>Старый текст:</b>\n{old_text}\n\n"
        f"<b>Новый текст:</b>\n{new_text}"
    )
    try:
        await bot.send_message(admin_id, text, parse_mode="HTML")
    except Exception:
        logging.exception("Не удалось отправить уведомление об изменении")

@dp.edited_message()
async def on_edited(m: types.Message):
    if not settings.get("track_edits", True):
        return
    chat_key = f"{m.chat.id}:{m.message_id}"
    last = settings.setdefault("last_messages", {})
    old_text = last.get(chat_key, "—")
    new_text = m.text or m.caption or ""
    last[chat_key] = new_text
    save_settings()

    name = m.from_user.first_name or "Пользователь"
    uname = f"(@{m.from_user.username})" if m.from_user.username else ""
    text = (
        f"<b>{name}{uname} изменил(а) сообщение</b>\n\n"
        f"<b>Старый текст:</b>\n{old_text}\n\n"
        f"<b>Новый текст:</b>\n{new_text}"
    )
    try:
        await m.answer(text, parse_mode="HTML")
    except Exception:
        logging.exception("Не удалось отправить уведомление об изменении")

@dp.message(F.text.regex(r"^\.(bold|italic|mono|underline|strike|quote|spoiler|fb|fi|fm|fu|fst|fq|fsp)\b"))
async def cmd_formats(m: types.Message):
    await send_typing(m.chat.id)
    result = parse_formats(m.text)
    await try_edit(m, result, parse_mode="HTML")

@dp.message(F.text.startswith(".mute"))
async def cmd_mute(m: types.Message):
    await try_delete(m)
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
    settings["mutes"][f"{m.chat.id}:{target}"] = until
    save_settings()
    await m.answer(f"🔇 Собеседник {target} в муте.")

@dp.message(F.text.startswith(".unmute"))
async def cmd_unmute(m: types.Message):
    await try_delete(m)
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
    settings["mutes"].pop(f"{m.chat.id}:{target}", None)
    save_settings()
    await m.answer("🔊 Размучен.")

@dp.message(F.text.startswith(".spam"))
async def cmd_spam(m: types.Message):
    await try_delete(m)
    parts = m.text.split(maxsplit=2)
    if len(parts) < 3:
        await m.answer("Напиши: <code>.spam 3 текст</code>", parse_mode="HTML")
        return
    try:
        n = min(int(parts[1]), 10)
    except:
        n = 3
    await send_typing(m.chat.id)
    for _ in range(n):
        await m.answer(parts[2])
        await asyncio.sleep(0.5)

@dp.message(F.text.startswith(".ls"))
async def cmd_ls(m: types.Message):
    await try_delete(m)
    txt = m.text[3:].strip()
    await send_typing(m.chat.id)
    for word in txt.split():
        await m.answer(word)
        await asyncio.sleep(0.3)

@dp.message(F.text.startswith(".clone"))
async def cmd_clone(m: types.Message):
    await try_delete(m)
    cid = str(m.chat.id)
    state = settings["clone"].get(cid, False)
    settings["clone"][cid] = not state
    save_settings()
    await m.answer(f"🔄 Clone {'включён' if not state else 'выключен'}.")

@dp.message(F.text.startswith(".rev "))
async def cmd_rev(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, m.text[5:][::-1])

@dp.message(F.text.startswith(".up "))
async def cmd_up(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, m.text[4:].upper())

@dp.message(F.text.startswith(".low "))
async def cmd_low(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, m.text[5:].lower())

@dp.message(F.text.startswith(".cap "))
async def cmd_cap(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, m.text[5:].title())

@dp.message(F.text.startswith(".mock "))
async def cmd_mock(m: types.Message):
    txt = m.text[6:]
    await send_typing(m.chat.id)
    await try_edit(m, "".join(c.upper() if i % 2 else c.lower() for i, c in enumerate(txt)))

@dp.message(F.text.startswith(".len "))
async def cmd_len(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, f"Длина: {len(m.text[5:])}")

@dp.message(F.text.startswith(".hash "))
async def cmd_hash(m: types.Message):
    txt = m.text[6:]
    await send_typing(m.chat.id)
    await try_edit(m, f"md5: {hashlib.md5(txt.encode()).hexdigest()}")

@dp.message(F.text.startswith(".base64 "))
async def cmd_base64(m: types.Message):
    txt = m.text[8:]
    await send_typing(m.chat.id)
    await try_edit(m, b64.b64encode(txt.encode()).decode())

@dp.message(F.text.startswith(".unbase64 "))
async def cmd_unbase64(m: types.Message):
    await send_typing(m.chat.id)
    try:
        txt = b64.b64decode(m.text[10:].strip()).decode()
        await try_edit(m, txt)
    except Exception:
        await try_edit(m, "Не удалось декодировать")

@dp.message(F.text.startswith(".word "))
async def cmd_word(m: types.Message):
    await try_delete(m)
    word = m.text[6:].strip().lower()
    if len(word) != 5 or not word.isalpha():
        await m.answer("🎮 Напиши слово из 5 букв: <code>.word клоун</code>", parse_mode="HTML")
        return
    await m.answer(f"🎮 Wordle начат со слова «{word.upper()}» (демо-режим).")

@dp.message(F.text == ".ttt")
async def cmd_ttt(m: types.Message):
    await try_delete(m)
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

@dp.message(F.text == ".roll")
async def cmd_roll(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, str(random.randint(1, 6)))

@dp.message(F.text.startswith(".dice"))
async def cmd_dice(m: types.Message):
    parts = m.text.split()
    n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 6
    n = max(2, min(n, 1000))
    await send_typing(m.chat.id)
    await try_edit(m, str(random.randint(1, n)))

@dp.message(F.text == ".coin")
async def cmd_coin(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, random.choice(["Орёл", "Решка"]))

@dp.message(F.text.startswith(".r "))
async def cmd_r_anim(m: types.Message):
    await try_delete(m)
    text = m.text[3:].strip()
    msg = await m.answer(text[:1] if text else "▫️")
    for i in range(2, len(text) + 1):
        if i % 3 == 0:
            await send_typing(m.chat.id)
        await msg.edit_text(text[:i])
        await asyncio.sleep(ANIM_DELAY)

@dp.message(F.text.startswith(".a "))
async def cmd_a_anim(m: types.Message):
    await try_delete(m)
    text = m.text[3:].strip()
    msg = await m.answer(text[:1].center(len(text)) if text else "▫️")
    for i in range(2, len(text) + 1):
        if i % 3 == 0:
            await send_typing(m.chat.id)
        await msg.edit_text(text[:i].center(len(text)))
        await asyncio.sleep(ANIM_DELAY)

@dp.message(F.text.startswith(".g "))
async def cmd_g_anim(m: types.Message):
    await try_delete(m)
    text = m.text[3:].strip()
    msg = await m.answer("🌊 " + (text[:1] if text else ""))
    for i in range(2, len(text) + 1):
        if i % 3 == 0:
            await send_typing(m.chat.id)
        await msg.edit_text("🌊 " + text[:i])
        await asyncio.sleep(ANIM_DELAY)

@dp.message(F.text == ".love")
async def cmd_love(m: types.Message):
    await try_delete(m)
    msg = await m.answer("❤️")
    for heart in ["🧡", "💛", "💚", "💙", "💜", "❤️"]:
        await asyncio.sleep(0.3)
        await msg.edit_text(heart)

@dp.message(F.text == ".secret")
async def cmd_secret(m: types.Message):
    await try_delete(m)
    await m.answer("🤫 Ты нашёл пасхалку! Держи секрет: <tg-spoiler>load keep — это просто имя бота 😉</tg-spoiler>", parse_mode="HTML")

@dp.message(F.text == ".time")
async def cmd_time(m: types.Message):
    await try_delete(m)
    now = datetime.now().strftime("%H:%M:%S")
    await m.answer(f"🕐 Сейчас {now}")

@dp.message(F.text == ".emoji")
async def cmd_emoji(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, random.choice(["😀", "😎", "🤖", "🔥", "⭐", "🎉"]))

@dp.message(F.text.startswith(".rd "))
async def cmd_rd(m: types.Message):
    parts = m.text.split()
    await send_typing(m.chat.id)
    if len(parts) >= 3 and parts[1].lstrip('-').isdigit() and parts[2].lstrip('-').isdigit():
        a, b = int(parts[1]), int(parts[2])
        await try_edit(m, str(random.randint(min(a,b), max(a,b))))
    else:
        await try_edit(m, "Напиши: .rd 1 100")

@dp.message(F.text == ".rand")
async def cmd_rand(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, str(random.randint(1, 100)))

@dp.message(F.text.startswith(".pick "))
async def cmd_pick(m: types.Message):
    items = m.text[6:].strip().split()
    await send_typing(m.chat.id)
    if len(items) < 2:
        await try_edit(m, "Напиши: .pick чай кофе")
        return
    await try_edit(m, random.choice(items))

@dp.message(F.text.startswith(".calc"))
async def cmd_calc(m: types.Message):
    expr = m.text[5:].strip().replace(",", ".").replace("x", "*").replace(":", "/")
    await send_typing(m.chat.id)
    if not re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expr):
        await try_edit(m, "Напиши: .calc 2+2")
        return
    try:
        res = eval(expr)
        await try_edit(m, f"{expr} = {res}")
    except Exception:
        await try_edit(m, "Ошибка в выражении")

@dp.message(F.text == ".crush")
async def cmd_crush(m: types.Message):
    await try_delete(m)
    await m.answer("💘 Секретная команда активирована... но это секрет 😉")

@dp.message(F.text == ".info")
async def cmd_info(m: types.Message):
    await try_delete(m)
    target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    uid = str(target.id)
    u = settings["users"].get(uid, {"name": target.first_name})
    await m.answer(
        f"👤 <b>Инфо:</b>\nИмя: {target.full_name}\nID: <code>{target.id}</code>\n"
        f"Забанен: {'да' if int(uid) in settings['banned'] else 'нет'}",
        parse_mode="HTML",
    )

@dp.message(F.text == ".id")
async def cmd_id(m: types.Message):
    target = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    await send_typing(m.chat.id)
    await try_edit(m, f"ID: {target.id}")

@dp.message(F.text == ".ping")
async def cmd_ping(m: types.Message):
    await send_typing(m.chat.id)
    await try_edit(m, "Pong!")

@dp.message(F.text == ".uptime")
async def cmd_uptime(m: types.Message):
    uptime = int(time.time() - START_TIME)
    h, rem = divmod(uptime, 3600)
    mnt, sec = divmod(rem, 60)
    await send_typing(m.chat.id)
    await try_edit(m, f"Uptime: {h}ч {mnt}м {sec}с")

@dp.message(F.text == ".quote")
async def cmd_quote_rand(m: types.Message):
    quotes = [
        "Лучше один раз сделать, чем сто раз подумать.",
        "Не откладывай на завтра то, что можно сделать сегодня.",
        "Кто ищет — тот всегда найдёт.",
        "Всё гениальное просто.",
        "Семь раз отмерь — один раз отрежь.",
    ]
    await send_typing(m.chat.id)
    await try_edit(m, random.choice(quotes))

@dp.message(F.text == ".joke")
async def cmd_joke(m: types.Message):
    jokes = [
        "— Как дела?\n— Как в сказке: чем дальше, тем страшнее 😂",
        "Программист — это тот, кто решает проблему, о которой вы не знали, способом, который вы не понимаете.",
        "— Ты почему опоздал?\n— Проснулся, а там уже утро.",
        "Купил книгу «Как стать миллионером». Прочитал. Теперь должен 500 рублей.",
    ]
    await send_typing(m.chat.id)
    await try_edit(m, random.choice(jokes))

@dp.message(F.text == ".fact")
async def cmd_fact(m: types.Message):
    facts = [
        "Мёд никогда не портится — даже через тысячи лет.",
        "У осьминога три сердца и голубая кровь.",
        "Бананы радиоактивны (совсем чуть-чуть).",
        "Венера вращается в обратную сторону по сравнению с Землёй.",
        "Кофе помогает проснуться не столько из-за кофеина, сколько из-за ожидания.",
    ]
    await send_typing(m.chat.id)
    await try_edit(m, random.choice(facts))

@dp.message(F.text.startswith(".dl "))
async def cmd_dl(m: types.Message):
    await try_delete(m)
    await m.answer("⚠️ Скачивание видео недоступно в этой версии.")

@dp.message(F.text.startswith(".auto "))
async def cmd_auto(m: types.Message):
    await try_delete(m)
    if not is_owner(m):
        return
    settings["auto"] = m.text[6:].strip()
    save_settings()
    await m.answer("☎️ Глобальный автоответчик включён.")

@dp.message(F.text.startswith(".autochat "))
async def cmd_autochat(m: types.Message):
    await try_delete(m)
    if not is_owner(m):
        return
    settings["autochat"] = m.text[9:].strip()
    save_settings()
    await m.answer("☎️ Автоответчик для чата включён.")

@dp.message(F.text == ".autostop")
async def cmd_autostop(m: types.Message):
    await try_delete(m)
    if not is_owner(m):
        return
    settings.pop("auto", None)
    save_settings()
    await m.answer("❌ Автоответчик выключен.")

@dp.message(F.text == ".autochatstop")
async def cmd_autochatstop(m: types.Message):
    await try_delete(m)
    if not is_owner(m):
        return
    settings.pop("autochat", None)
    save_settings()
    await m.answer("❌ Автоответчик чата выключен.")

@dp.message()
async def auto_reply(m: types.Message):
    chat_key = f"{m.chat.id}:{m.message_id}"
    settings.setdefault("last_messages", {})[chat_key] = m.text or ""
    save_settings()

    if is_owner(m):
        touch_activity()
        if m.text and not m.text.startswith("."):
            settings["replies"].append(m.text)
            if not settings["enabled"]:
                settings["enabled"] = True
            save_settings()
            await send_typing(m.chat.id)
            await m.answer(
                f"✅ <b>Автоответ №{len(settings['replies'])} добавлен:</b>\n«{m.text}»\n\n"
                f"Всего автоответов: {len(settings['replies'])}\n"
                f"📝 Список — /list · 🗑 Удалить — /del номер · 🧹 Очистить — /clear",
                parse_mode="HTML",
            )
        return
    remember_user(m)
    if is_banned(m.from_user.id):
        return
    if not secretary_connected():
        await send_typing(m.chat.id)
        await m.answer(connect_instruction_text(), parse_mode="HTML")
        return
    p = get_profile(m.from_user.id)
    if p["enabled"] and p["replies"] and is_offline():
        if not can_reply(m.from_user.id):
            return
        await send_typing(m.chat.id)
        await m.answer(random.choice(p["replies"]))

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
