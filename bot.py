import asyncio
import os
from threading import Thread

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from flask import Flask

TOKEN = os.getenv("BOT_TOKEN")  # токен задаётся в Render → Environment
if not TOKEN:
    raise ValueError("Не задана переменная окружения BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- КЛАВИАТУРЫ ---

main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📝 Начать тест"), KeyboardButton(text="ℹ️ О боте")]
    ],
    resize_keyboard=True,
)

quiz_kb = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="Python", callback_data="ans_python")],
        [InlineKeyboardButton(text="HTML", callback_data="ans_html")],
        [InlineKeyboardButton(text="C++", callback_data="ans_cpp")],
    ]
)

# --- ОБРАБОТЧИКИ ---

@dp.message(CommandStart())
async def cmd_start(message: Message):
    first_name = message.from_user.first_name if message.from_user else "друг"
    await message.answer(
        f"Привет, {first_name}! 👋\n"
        "Это тестовый бот. Выбери действие в меню ниже:",
        reply_markup=main_kb,
    )


@dp.message(F.text == "ℹ️ О боте")
async def about_bot(message: Message):
    await message.answer(
        "Я создан для проверки кнопок, текста и мини-викторин!"
    )


@dp.message(F.text == "📝 Начать тест")
async def start_quiz(message: Message):
    await message.answer(
        "❓ Вопрос 1:\nНа каком языке написан этот бот?",
        reply_markup=quiz_kb,
    )


@dp.callback_query(F.data.startswith("ans_"))
async def check_answer(callback: CallbackQuery):
    answer = callback.data.split("_", 1)[1]

    if callback.message:
        if answer == "python":
            await callback.message.edit_text(
                "✅ Верно! Бот написан на Python."
            )
        else:
            await callback.message.edit_text(
                "❌ Неправильно. Попробуй нажать «Начать тест» еще раз!"
            )

    await callback.answer()


# --- KEEP-ALIVE: HTTP-сервер для Render ---

app = Flask(__name__)


@app.route("/")
def home():
    return "бот живой"


def keep_alive():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, use_reloader=False)


# --- ЗАПУСК ---

async def main():
    Thread(target=keep_alive, daemon=True).start()
    print("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
