import asyncio, json, logging, os, random
from threading import Thread

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, CommandObject
from flask import Flask

TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

SET_FILE = "settings.json"
logging.basicConfig(level=logging.INFO)

DEFAULT_SETTINGS = {
    "enabled": True,
    "replies": ["🌙 Хозяин сейчас не на связи. Твоё сообщение получено — отвечу позже!"],
    "greeting": "Привет, {name}! 👋 Хозяина нет на связи, я его автоответчик. Пиши — всё запомню 😉",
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

OWNER_MENU = (
    "⚙️ <b>Меню хозяина</b>\n\n"
    "✍️ Просто напиши мне фразу — она добавится в ответы гостям\n"
    "📝 <b>/list</b> — показать все фразы\n"
    "🗑 <b>/del номер</b> — удалить фразу\n"
    "🧹 <b>/clear</b> — удалить все фразы\n"
    "🚪 <b>/greeting</b> текст — приветствие для гостей\n"
    "✅ <b>/on</b> — включить автоответчик\n"
    "🛑 <b>/off</b> — выключить автоответчик\n"
    "📊 <b>/status</b> — текущие настройки\n"
    "❓ <b>/help</b> — это меню ещё раз"
)

@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    if is_owner(m):
        await m.answer(OWNER_MENU, parse_mode="HTML")
    else:
        await m.answer(settings["greeting"].format(name=m.from_user.first_name))

@dp.message(Command("help"))
async def cmd_help(m: types.Message):
    await m.answer(OWNER_MENU if is_owner(m) else settings["greeting"].format(name=m.from_user.first_name))

@dp.message(Command("myid"))
async def cmd_myid(m: types.Message):
    await m.answer(f"🪪 Твой ID: <code>{m.from_user.id}</code>", parse_mode="HTML")

@dp.message(Command("list"))
async def cmd_list(m: types.Message):
    if not is_owner(m):
        return
    if not settings["replies"]:
        await m.answer("📝 Список пуст. Напиши мне фразу — и она появится здесь!")
        return
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(settings["replies"], 1))
    await m.answer(f"📝 <b>Фразы для гостей:</b>\n\n{lines}\n\nВсего: {len(settings['replies'])}", parse_mode="HTML")

@dp.message(Command("del"))
async def cmd_del(m: types.Message, command: CommandObject):
    if not is_owner(m):
        return
    if not command.args or not command.args.strip().isdigit():
        await m.answer("🗑 Напиши так: <code>/del 2</code> — удалит фразу под номером 2", parse_mode="HTML")
        return
    idx = int(command.args.strip()) - 1
    if 0 <= idx < len(settings["replies"]):
        removed = settings["replies"].pop(idx)
        save_settings()
        await m.answer(f"🗑 Удалил фразу:\n«{removed}»\n\nОсталось: {len(settings['replies'])}")
    else:
        await m.answer(f"❌ Нет фразы с номером {idx + 1}. Посмотри список: /list")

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
        f"📊 <b>Статус:</b> {state}\n\n"
        f"✍️ <b>Фразы ({len(settings['replies'])}):</b>\n{phrases}",
        parse_mode="HTML",
    )

@dp.message()
async def auto_reply(m: types.Message):
    if is_owner(m):
        if m.text:
            settings["replies"].append(m.text)
            if not settings["enabled"]:
                settings["enabled"] = True
            save_settings()
            await m.answer(
                f"✅ <b>Добавил!</b> Теперь фраз {len(settings['replies'])}.\n\n"
                f"«{m.text}»\n\n"
                f"Бот будет присылать их гостям по очереди, случайно.\n"
                f"📝 Список — /list · 🗑 Удалить — /del номер · 🛑 Выключить — /off",
                parse_mode="HTML",
            )
        return
    if settings["enabled"] and settings["replies"]:
        await m.answer(random.choice(settings["replies"]))

@dp.business_message()
async def business_reply(m):
    # Сообщения в твоих личных чатах — отвечаем от твоего имени
    if is_owner(m):
        return  # свои исходящие не трогаем
    if settings["enabled"] and settings["replies"]:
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
