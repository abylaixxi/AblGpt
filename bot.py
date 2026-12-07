
import os
import re
import json
import sqlite3
import asyncio
import logging
import io

from pathlib import Path
from uuid import uuid4
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    InlineQueryHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

from telegram.constants import ChatAction


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
DB_PATH = BASE_DIR / "ablgpt.db"

load_dotenv(dotenv_path=ENV_PATH, override=True)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

MODEL = "openrouter/free"
MAX_HISTORY = 20

if not TELEGRAM_TOKEN or not OPENROUTER_API_KEY:
    raise RuntimeError(
        "TELEGRAM_TOKEN or OPENROUTER_API_KEY is missing!"
    )


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)

# Do not print Telegram bot tokens in HTTP logs
logging.getLogger("httpx").setLevel(logging.WARNING)


# ==========================================
# OPENROUTER CONNECTION
# ==========================================

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={
        "HTTP-Referer": "https://ablgpt.onrender.com",
        "X-Title": "AblGpt"
    },
    timeout=60.0,
    max_retries=2
)


# ==========================================
# AI MODES
# ==========================================

MODES = {
    "general": {
        "name": "General AI",
        "prompt": (
            "You are AblGpt, a helpful and friendly AI assistant. "
            "Answer clearly, accurately and naturally. "
            "Adapt your response to the user's language."
        )
    },

    "programmer": {
        "name": "Programmer",
        "prompt": (
            "You are an experienced software developer. "
            "Help users understand programming, debug code "
            "and develop software. Explain solutions step by step. "
            "Provide clean code examples and mention potential errors."
        )
    },

    "translator": {
        "name": "Translator",
        "prompt": (
            "You are a professional translator. "
            "Translate the user's text into Russian by default. "
            "If the user explicitly specifies another target language, "
            "use that language instead. "
            "Preserve the original meaning, tone and context. "
            "Do not add unnecessary explanations. "
            "If the user asks a question rather than requests translation, "
            "answer normally."
        )
    },

    "writer": {
        "name": "Writer",
        "prompt": (
            "You are a professional writer and editor. "
            "Help users create, improve and rewrite texts. "
            "Pay attention to grammar, clarity, structure and tone. "
            "Adapt your writing style to the user's request."
        )
    },

    "teacher": {
        "name": "Teacher",
        "prompt": (
            "You are a patient and knowledgeable teacher. "
            "Explain difficult topics in simple language. "
            "Use examples and step-by-step explanations. "
            "Adapt explanations to the student's knowledge level."
        )
    }
}


# ==========================================
# DATABASE
# ==========================================

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                user_id INTEGER NOT NULL,
                chat_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                history TEXT NOT NULL,
                PRIMARY KEY (user_id, chat_id, mode)
            )
        """)

        conn.commit()

    logger.info("SQLite database initialized")


def load_history(user_id, chat_id, mode, system_prompt):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            """
            SELECT history
            FROM chat_history
            WHERE user_id = ?
            AND chat_id = ?
            AND mode = ?
            """,
            (user_id, str(chat_id), mode)
        ).fetchone()

    if row:
        try:
            history = json.loads(row[0])

            if (
                isinstance(history, list)
                and history
                and isinstance(history[0], dict)
                and history[0].get("role") == "system"
            ):
                return history

        except (json.JSONDecodeError, AttributeError, TypeError):
            logger.warning("Invalid saved history. Starting a new one.")

    return [system_prompt.copy()]


def save_history(user_id, chat_id, mode, history):
    history_json = json.dumps(
        history,
        ensure_ascii=False
    )

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO chat_history
            (user_id, chat_id, mode, history)
            VALUES (?, ?, ?, ?)
            """,
            (
                user_id,
                str(chat_id),
                mode,
                history_json
            )
        )

        conn.commit()


def delete_history(user_id, chat_id, mode):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            DELETE FROM chat_history
            WHERE user_id = ?
            AND chat_id = ?
            AND mode = ?
            """,
            (user_id, str(chat_id), mode)
        )

        conn.commit()


# ==========================================
# USER SETTINGS
# ==========================================

def get_user_mode(context):
    mode = context.user_data.get("mode", "general")

    if mode not in MODES:
        return "general"

    return mode


# ==========================================
# AI RESPONSE
# ==========================================

def get_gpt_response(user_id, chat_id, mode, user_message):

    if mode not in MODES:
        mode = "general"

    system_prompt = {
        "role": "system",
        "content": MODES[mode]["prompt"]
    }

    history = load_history(
        user_id,
        chat_id,
        mode,
        system_prompt
    )

    history.append({
        "role": "user",
        "content": user_message
    })

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=history,
            max_tokens=1000
        )

        bot_reply = response.choices[0].message.content

        if not bot_reply:
            raise ValueError("AI returned an empty response")

        bot_reply = bot_reply.strip()

        history.append({
            "role": "assistant",
            "content": bot_reply
        })

        if len(history) > MAX_HISTORY + 1:
            history = (
                [system_prompt.copy()]
                + history[-MAX_HISTORY:]
            )

        save_history(
            user_id,
            chat_id,
            mode,
            history
        )

        return bot_reply

    except Exception:
        logger.exception("OpenRouter request failed")
        raise


# ==========================================
# MODE KEYBOARD
# ==========================================

def get_mode_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "💬 General AI",
                callback_data="mode:general"
            ),
            InlineKeyboardButton(
                "💻 Programmer",
                callback_data="mode:programmer"
            )
        ],

        [
            InlineKeyboardButton(
                "🌍 Translator",
                callback_data="mode:translator"
            ),
            InlineKeyboardButton(
                "✍️ Writer",
                callback_data="mode:writer"
            )
        ],

        [
            InlineKeyboardButton(
                "🎓 Teacher",
                callback_data="mode:teacher"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# START COMMAND
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    context.user_data["mode"] = "general"

    await update.message.reply_text(
        "Привет! Я AblGpt — твой AI-ассистент.\n\n"
        "Я могу помогать с программированием, переводами, "
        "текстами и обучением.\n\n"
        "Выбери режим работы:",
        reply_markup=get_mode_keyboard()
    )


# ==========================================
# MODE COMMAND
# ==========================================

async def mode_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "Выбери режим AI:",
        reply_markup=get_mode_keyboard()
    )


# ==========================================
# CHANGE MODE
# ==========================================

async def change_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query

    await query.answer()

    selected_mode = query.data.split(":", 1)[1]

    if selected_mode not in MODES:
        return

    context.user_data["mode"] = selected_mode

    mode_name = MODES[selected_mode]["name"]

    await query.edit_message_text(
        f"✅ Режим изменён: {mode_name}\n\n"
        "Теперь можешь отправить мне сообщение.\n\n"
        "История каждого режима хранится отдельно."
    )


# ==========================================
# CLEAR HISTORY
# ==========================================

async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    mode = get_user_mode(context)

    delete_history(
        user_id,
        chat_id,
        mode
    )

    await update.message.reply_text(
        f"🧹 История режима {MODES[mode]['name']} очищена."
    )


# ==========================================
# EXPORT HISTORY
# ==========================================

async def export_history(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    mode = get_user_mode(context)

    system_prompt = {
        "role": "system",
        "content": MODES[mode]["prompt"]
    }

    history = load_history(
        user_id,
        chat_id,
        mode,
        system_prompt
    )

    messages = [
        message for message in history
        if message.get("role") in ("user", "assistant")
    ]

    if not messages:
        await update.message.reply_text(
            "📭 История пока пуста. Нечего экспортировать."
        )
        return

    mode_name = MODES[mode]["name"]

    lines = [
        "AblGpt - Chat History",
        f"Mode: {mode_name}",
        f"Date: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        "=" * 40,
        ""
    ]

    for message in messages:

        role = (
            "Вы"
            if message["role"] == "user"
            else "AblGpt"
        )

        lines.append(f"{role}:")
        lines.append(message.get("content", ""))
        lines.append("")
        lines.append("-" * 40)
        lines.append("")

    file_content = "\n".join(lines)

    file_buffer = io.BytesIO(
        file_content.encode("utf-8")
    )

    filename = (
        f"ablgpt_{mode}_"
        f"{datetime.now():%Y%m%d_%H%M%S}.txt"
    )

    file_buffer.name = filename

    await update.message.reply_document(
        document=file_buffer,
        filename=filename,
        caption=f"📄 История переписки — {mode_name}"
    )


# ==========================================
# SEND LONG MESSAGES
# ==========================================

async def send_long_message(message, text):

    limit = 4000

    for i in range(0, len(text), limit):
        await message.reply_text(
            text[i:i + limit]
        )


# ==========================================
# PRIVATE MESSAGES
# ==========================================

async def handle_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not update.message or not update.message.text:
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    user_message = update.message.text.strip()

    if not user_message:
        return

    mode = get_user_mode(context)

    await context.bot.send_chat_action(
        chat_id=chat_id,
        action=ChatAction.TYPING
    )

    try:
        bot_reply = await asyncio.to_thread(
            get_gpt_response,
            user_id,
            chat_id,
            mode,
            user_message
        )

        await send_long_message(
            update.message,
            bot_reply
        )

    except Exception:
        logger.exception("AI request failed")

        await update.message.reply_text(
            "Не удалось получить ответ от AI. "
            "Попробуй ещё раз немного позже."
        )


# ==========================================
# GROUP MENTIONS
# ==========================================

async def mention_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):

    message = update.message

    if not message or not message.text:
        return

    bot_username = context.bot.username

    if not bot_username:
        return

    pattern = rf"@{re.escape(bot_username)}\b"

    if not re.search(pattern, message.text, flags=re.IGNORECASE):
        return

    question = re.sub(
        pattern,
        "",
        message.text,
        flags=re.IGNORECASE
    ).strip()

    if not question:
        await message.reply_text(
            "Привет! Напиши свой вопрос после упоминания меня."
        )
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    mode = get_user_mode(context)

    await context.bot.send_chat_action(
        chat_id=chat_id,
        action=ChatAction.TYPING
    )

    try:
        answer = await asyncio.to_thread(
            get_gpt_response,
            user_id,
            chat_id,
            mode,
            question
        )

        await send_long_message(
            message,
            answer
        )

    except Exception:
        logger.exception("Group AI request failed")

        await message.reply_text(
            "Не удалось получить ответ от AI."
        )


# ==========================================
# INLINE MODE
# ==========================================

async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.inline_query.query.strip()

    if not query:
        return

    user_id = update.inline_query.from_user.id

    try:
        response = await asyncio.to_thread(
            get_gpt_response,
            user_id,
            "inline",
            "general",
            query
        )

        result = [
            InlineQueryResultArticle(
                id=str(uuid4()),
                title="Ответ от AblGpt",
                description="AI-generated response",
                input_message_content=InputTextMessageContent(
                    response
                )
            )
        ]

        await update.inline_query.answer(result)

    except Exception:
        logger.exception("Inline request failed")

        await update.inline_query.answer(
            [],
            switch_pm_text="Попробовать в чате",
            switch_pm_parameter="start"
        )


# ==========================================
# MAIN
# ==========================================

def main():

    init_db()

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("mode", mode_command))
    app.add_handler(CommandHandler("clear", clear_history))
    app.add_handler(CommandHandler("export", export_history))

    # Mode buttons
    app.add_handler(
        CallbackQueryHandler(
            change_mode,
            pattern=r"^mode:"
        )
    )

    # Group messages
    app.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.TEXT
            & ~filters.COMMAND,
            mention_handler
        )
    )

    # Private messages
    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.TEXT
            & ~filters.COMMAND,
            handle_messages
        )
    )

    # Inline mode
    app.add_handler(InlineQueryHandler(inline_query))

    logger.info("AblGpt started successfully!")

    app.run_polling()


if __name__ == "__main__":
    main()
