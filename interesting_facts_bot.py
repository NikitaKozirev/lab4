import os
import json
import random
import logging

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ==============================
# НАСТРОЙКИ
# ==============================

# Токен лучше хранить в переменной окружения BOT_TOKEN
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow")
DAILY_HOUR = int(os.getenv("DAILY_HOUR", "9"))
DAILY_MINUTE = int(os.getenv("DAILY_MINUTE", "0"))

BASE_DIR = Path(__file__).resolve().parent
FACTS_FILE = BASE_DIR / "facts.txt"
SUBSCRIBERS_FILE = BASE_DIR / "subscribers.json"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ==============================
# РАБОТА С ФАКТАМИ
# ==============================

def load_facts():
    """Загружает факты из файла facts.txt."""

    if not FACTS_FILE.exists():
        logger.error("Файл facts.txt не найден!")
        return []

    try:
        with open(FACTS_FILE, "r", encoding="utf-8") as file:
            facts = [
                line.strip()
                for line in file
                if line.strip()
            ]

        return facts

    except OSError:
        logger.exception("Ошибка чтения файла facts.txt")
        return []


# ==============================
# РАБОТА С ПОДПИСЧИКАМИ
# ==============================

def load_subscribers():
    """Загружает список подписчиков."""

    if not SUBSCRIBERS_FILE.exists():
        return {}

    try:
        with open(
            SUBSCRIBERS_FILE,
            "r",
            encoding="utf-8",
        ) as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        logger.exception("Ошибка чтения subscribers.json")
        return {}


def save_subscribers(subscribers):
    """Сохраняет список подписчиков."""

    temp_file = SUBSCRIBERS_FILE.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(
            subscribers,
            file,
            ensure_ascii=False,
            indent=4,
        )

    temp_file.replace(SUBSCRIBERS_FILE)


# ==============================
# ВЫБОР ФАКТА БЕЗ ПОВТОРОВ
# ==============================

def get_random_fact(user_id):
    """Выбирает факт без повторов до окончания списка."""

    facts = load_facts()

    if not facts:
        return "Пока нет доступных фактов. Проверь файл facts.txt."

    subscribers = load_subscribers()
    user_id = str(user_id)

    if user_id not in subscribers:
        subscribers[user_id] = {
            "remaining": list(range(len(facts)))
        }

    user_data = subscribers[user_id]
    remaining = user_data.get("remaining", [])

    # Убираем некорректные индексы, если файл фактов изменился
    remaining = [
        index for index in remaining
        if isinstance(index, int)
        and 0 <= index < len(facts)
    ]

    # Когда факты закончились, начинаем новый круг
    if not remaining:
        remaining = list(range(len(facts)))
        random.shuffle(remaining)

    index = random.choice(remaining)
    remaining.remove(index)

    user_data["remaining"] = remaining
    save_subscribers(subscribers)

    return facts[index]


# ==============================
# КОМАНДА /START
# ==============================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)

    subscribers = load_subscribers()

    if user_id not in subscribers:
        subscribers[user_id] = {
            "remaining": list(range(len(load_facts())))
        }

    save_subscribers(subscribers)

    keyboard = [
        [
            InlineKeyboardButton(
                "Показать интересный факт 💡",
                callback_data="show_fact",
            )
        ]
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        "Привет! 👋\n\n"
        "Добро пожаловать в «Мир интересных фактов»!\n\n"
        "Здесь можно узнавать необычные и познавательные "
        "факты на разные темы.\n\n"
        "Нажми на кнопку ниже, чтобы получить свой первый факт! ✨\n\n"
        "Ежедневные напоминания включены. Чтобы отключить их, "
        "напиши /stop.",
        reply_markup=reply_markup,
    )


# ==============================
# ПОКАЗ ФАКТА
# ==============================

async def show_fact(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    await query.answer()

    fact = get_random_fact(query.from_user.id)

    keyboard = [
        [
            InlineKeyboardButton(
                "Ещё один факт 🔄",
                callback_data="show_fact",
            )
        ]
    ]

    await query.edit_message_text(
        text="💡 ИНТЕРЕСНЫЙ ФАКТ\n\n"
             f"{fact}\n\n"
             "Узнавай новое каждый день! 🌍",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ==============================
# ЕЖЕДНЕВНАЯ РАССЫЛКА
# ==============================

async def daily_fact(context: ContextTypes.DEFAULT_TYPE):
    subscribers = load_subscribers()

    keyboard = [
        [
            InlineKeyboardButton(
                "Узнать факт 💡",
                callback_data="show_fact",
            )
        ]
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    for user_id in list(subscribers.keys()):
        try:
            await context.bot.send_message(
                chat_id=int(user_id),
                text=(
                    "☀️ Доброе утро!\n\n"
                    "Пора узнать что-нибудь новое.\n\n"
                    "Твой интересный факт уже ждёт тебя!"
                ),
                reply_markup=reply_markup,
            )

        except Exception:
            logger.exception(
                "Не удалось отправить сообщение пользователю %s",
                user_id,
            )


# ==============================
# КОМАНДА /STOP
# ==============================

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    subscribers = load_subscribers()

    if user_id in subscribers:
        del subscribers[user_id]
        save_subscribers(subscribers)

        await update.message.reply_text(
            "Ты отключил ежедневные напоминания. 👍\n\n"
            "Чтобы снова включить их, напиши /start."
        )
    else:
        await update.message.reply_text(
            "Ежедневные напоминания уже отключены."
        )


# ==============================
# КОМАНДА /TODAY
# ==============================

async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    fact = get_random_fact(update.effective_user.id)

    await update.message.reply_text(
        "💡 ТВОЙ ФАКТ НА СЕГОДНЯ\n\n"
        f"{fact}\n\n"
        "Оставайся любознательным! 🌟"
    )


# ==============================
# ЗАПУСК БОТА
# ==============================

def main():
    if not BOT_TOKEN:
        raise ValueError(
            "Не найден BOT_TOKEN! "
            "Укажи токен в переменной окружения BOT_TOKEN."
        )

    if not load_facts():
        raise ValueError(
            "Файл facts.txt не найден или в нём нет фактов."
        )

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    # Команды
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("stop", stop)
    )

    application.add_handler(
        CommandHandler("today", today)
    )

    # Кнопка показа факта
    application.add_handler(
        CallbackQueryHandler(
            show_fact,
            pattern="^show_fact$",
        )
    )

    # Ежедневная рассылка
    if application.job_queue is not None:
        application.job_queue.run_daily(
            daily_fact,
            time=time(
                hour=DAILY_HOUR,
                minute=DAILY_MINUTE,
                tzinfo=ZoneInfo(TIMEZONE),
            ),
            name="daily_fact",
        )
    else:
        logger.warning(
            "Ежедневная рассылка отключена: установи "
            "python-telegram-bot[job-queue]."
        )

    logger.info("Бот «Мир интересных фактов» запущен!")
    application.run_polling()


if __name__ == "__main__":
    main()
