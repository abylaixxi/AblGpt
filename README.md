# AblGpt — AI Telegram Assistant

AblGpt is a Telegram AI assistant powered by OpenRouter. It provides multiple specialized AI modes, maintains conversation history, and supports private chats, group mentions, and Telegram Inline Mode.

## Features

- **Five AI modes**
  - General AI — general-purpose assistant
  - Programmer — programming help and debugging
  - Translator — text translation
  - Writer — writing and text improvement
  - Teacher — explanations and learning assistance
- **Conversation memory** — saves chat history in SQLite.
- **Separate histories** — conversations are stored independently for each user, chat, and AI mode.
- **Mode management** — switch between AI modes using interactive Telegram buttons or `/mode`.
- **Export conversations** — download chat history as a TXT file using `/export`.
- **Clear history** — reset the current mode's conversation using `/clear`.
- **Group support** — interact with the bot by mentioning its username.
- **Inline Mode** — request AI responses directly from Telegram's inline interface.
- **Long message handling** — automatically splits long responses into smaller Telegram messages.

## Tech Stack

- Python
- python-telegram-bot
- OpenAI Python SDK
- OpenRouter API
- SQLite
- python-dotenv

## Architecture

1. A user sends a message to the Telegram bot.
2. The bot identifies the selected AI mode.
3. The conversation history is retrieved from SQLite.
4. The request is sent to the selected LLM through OpenRouter.
5. The response is returned to Telegram.
6. The updated conversation history is saved in SQLite.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/abylaixxi/AblGpt.git
cd AblGpt
```

### 2. Create a virtual environment

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
TELEGRAM_TOKEN=your_telegram_bot_token
OPENROUTER_API_KEY=your_openrouter_api_key
```

Get a Telegram bot token from [@BotFather](https://t.me/BotFather).

Get an API key from [OpenRouter](https://openrouter.ai/).

### 5. Run the bot

```bash
python bot.py
```

## Telegram Commands

| Command | Description |
|---|---|
| `/start` | Start the bot and display AI modes |
| `/mode` | Select an AI mode |
| `/clear` | Clear the current mode's conversation history |
| `/export` | Export the current conversation as a TXT file |

## Database

AblGpt uses SQLite to store conversation history.

The database is created automatically when the bot starts. Conversation records are separated by user ID, chat ID, and AI mode.

The database file (`ablgpt.db`) is generated locally and is not intended to be committed to the repository.

## Security

- API keys and Telegram tokens are stored in environment variables.
- The `.env` file is excluded from Git using `.gitignore`.
- Local conversation database files are excluded from the repository.

## Project Status

A personal project developed to explore Python, Telegram Bot API integration, LLM APIs, prompt engineering, and conversation management.
