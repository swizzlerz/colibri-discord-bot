# Colibri Discord Companion ( v0.9.4.3-beta )

[![Install with Pinokio](https://img.shields.io/badge/Install%20with-Pinokio-blueviolet?style=for-the-badge
)](https://pinokio.co/apps/github-com-swizzlerz-colibri-discord-bot)

A lightweight, 14-file Python Discord bot that connects your private Discord server or DMs to your local Colibri AI server and Ollama vision models on Windows (built to run cleanly inside Pinokio).

> **Tested & Supported Engine Versions:** Verified on **December 29, 2026** with [**Colibri**](https://github.com/JustVugg/colibri "Colibri GitHub Releases") **`v2.5.0`** and [**Ollama**](https://ollama.com "Ollama GitHub Releases") **`v0.40.26`**.


## Features

* **Local AI Chat (`Colibri`):** Routes messages to your local OpenAI-compatible Colibri server (`qwen3.6-colibri`) with toggleable thinking spoilers (`!think`).
* **Local Vision (`Ollama`):** Attach up to 2 images to analyze them with `gemma4:e2b` (auto-unloads from VRAM after 5 minutes).
* **Smart VRAM Management:** Monitor live GPU VRAM and system RAM (`!vram`), check loaded Ollama models (`!ps`), manually shutdown Colibri (`!colibri stop`) or Ollama (`!ollama stop`), or let the background watcher auto-unload Colibri after inactivity (`IDLE_UNLOAD_MINUTES`).
* **Live Web Search & Weather:** Automatic or manual (`!search`) DuckDuckGo web search, webpage summarization (`!open <url>`), and live weather lookups via `wttr.in` with automatic fallback to `Open-Meteo`.
* **Persistent & Gaming-Friendly Reminders, Channel Toggles & Stats:** Natural-language reminders (`!remind me in 30m to check laundry`), private server reminders (`!remind private ...`), per-user numbered countdown lists (`!reminders`), interactive DM cancellation (`!remind cancel`, `!reminders clear`), per-channel `!think`/`!web` toggles, and usage stats (`!stats`) saved atomically to JSON across restarts. Because reminders run purely in lightweight Python with **zero AI inference or GPU VRAM usage**, DM alerts pop right onto your **Steam / PC game overlay** (when Discord's Game Overlay is enabled) without needing Colibri or Ollama running.
* **Reply-Aware History & Forwarded Messages:** Reply to any earlier message or code attachment to rebuild conversation context across restarts, or forward messages and files from other channels directly to the bot.
* **Smart Code & Long-Reply Formatting:** Extracts generated code blocks into downloadable, topic-named files (`.py`, `.js`, `.html`, `.json`, `.bat`, etc.), splits long explanations into readable mobile messages, and saves huge or requested text outputs to named `.txt` files.
* **File Attachments:** Drop or forward `.py`, `.txt`, `.js`, `.json`, `.html`, `.css`, `.bat`, `.sh`, `.md`, `.csv`, or `.log` files into chat for analysis.
* **Access Control & Security:** Locked strictly to `MY_USER_ID` (supports a single ID or comma-separated approved IDs), blocks local/private network and DNS-rebinding SSRF URLs, and wraps web/file inputs in untrusted data tags.

---

## Project Structure

### Part 1: Core Discord Bot (14 Python Files)
```text
colibri-discord-bot/
├── bot.py                      # Discord client, message routing, & idle VRAM watcher
├── commands.py                 # Chat, search, webpage, & toggle command routing
├── system_commands.py          # Owner, server, GPU/VRAM, stats, & error log commands
├── reminders.py                # Reminder commands, JSON persistence, fallback markers, & timers
├── reminder_actions.py         # Human-readable countdown formatting & word-safe text trimming
├── ai_engin.py                 # Colibri lifecycle, reply-chain context, & Qwen chat API
├── ollama_vision.py            # Ollama image analysis & VRAM unload/status checks
├── web_tools.py                # DuckDuckGo web search & SSRF/DNS-rebinding-safe URL reader
├── weather.py                  # Live weather lookups (wttr.in + Open-Meteo fallback)
├── memory.py                   # Per-channel chat history, message ID tracking, & stats.json
├── channel_prefs.py            # Atomic JSON persistence for per-channel !think & !web toggles
├── config.py                   # Environment loader, validation, & system prompt
├── version.py                  # Bot version & build metadata
├── utils.py                    # Rotating error.log handler, tag sanitizer, & code/text splitter
├── discord_token.env.example   # Safe configuration template
├── .gitignore                  # Prevents secrets and runtime files from uploading
├── CHANGELOG.md                # Release history & version notes
└── README.md                   # This guide
```

### Part 2: Pinokio One-Click Integration (Optional)
```text
├── pinokio.js                  # Pinokio sidebar menu (Start, Edit Config, Update)
├── install.json                # Creates venv, installs packages, & copies config template
├── start.json                  # Launches bot.py inside the Pinokio environment
└── update.json                 # Pulls latest GitHub changes & updates packages
```

---

## Pinokio Setup (One-Click Install)

If you run your local AI tools inside **Pinokio** on Windows:

1. Open **Pinokio** and click the **Explore** button.
2. Click the **search app bar** on the right, paste the repository URL below, and click **Install**:
   ```text
   https://github.com/swizzlerz/colibri-discord-bot/
   ```
3. On the download prompt, keep the branch set to **`main`** (or click **Install Latest**), leave the folder name as `colibri-discord-bot.git` (or enter your preferred folder name), and click **Download**.
4. When the app page opens, leave **Protection** turned **OFF**, click **Install** (and click **Install** once more in the main window if prompted) to create the virtual environment, install dependencies, and generate your `discord_token.env` config file.
5. **Verify Colibri first:** Launch **Colibri** once on its own (via its desktop app or Pinokio/terminal setup) to download your chosen model, pick your GPU backend/context settings, and verify it responds normally before connecting the Discord bridge.
6. Click **Edit Config** in the left sidebar to open `discord_token.env`, fill in your `DISCORD_TOKEN`, `MY_USER_ID`, `COLIBRI_DIR`, and `COLIBRI_MODEL_PATH` (the exact folder path to your downloaded model, e.g. `~\colibri-models\qwen36-35b`), and save the file.
7. Make sure **Message Content Intent** is enabled for your bot in the [Discord Developer Portal](https://discord.com "Discord Developer Portal") (**Bot** -> **Message Content Intent** -> **Save Changes**).
8. Click **Start Bot** to launch the companion.

*(To pull future updates from GitHub without overwriting your saved config, stop the bot and click **Update** in the Pinokio sidebar.)*

### Creating Your Discord Bot Token
1. Open the [Discord Developer Portal](https://discord.com/developers/home "Discord Developer Portal") and click **New Application**.
2. Go to the **Bot** tab on the left, click **Reset Token** (or **Add Bot**), and copy your token into `discord_token.env` as `DISCORD_TOKEN`.
3. Under **Privileged Gateway Intents** on that same **Bot** page, turn ON **Message Content Intent** (required so the bot can read commands and messages) and click **Save Changes**.
4. Go to **OAuth2 → URL Generator**, select `bot`, check **Send Messages**, **Read Message History**, and **Attach Files** (plus **Manage Messages** if you want `!remind private` to auto-delete command messages in server channels), then open the generated link to invite the bot to your server.


## Manual Setup (Windows)

1. **Install Python dependencies:**
   Open a terminal in the project folder and run:
   ```bash
   pip install -r requirements.txt
   ```

2. **Verify Colibri first:**
   Start **Colibri** once by itself (via its installer/app or terminal) to download your model and confirm your GPU, port, and context settings work properly before starting the bot.

3. **Create your config file:**
   Copy `discord_token.env.example` and rename it to **`discord_token.env`**, then fill in your settings:
   ```env
   # --- Required Settings ---
   DISCORD_TOKEN=YOUR_DISCORD_BOT_TOKEN_HERE
   MY_USER_ID=123456789012345678
   COLIBRI_DIR=C:\Colibri
   # -------------------------

   AUTO_START_COLIBRI=true
   # Auto-stop Colibri after X minutes of inactivity to free VRAM (0 = disabled)
   IDLE_UNLOAD_MINUTES=30
   # Max recent messages kept per channel in memory
   MAX_HISTORY=10

   # Context, token & timeout limits (safe defaults for 8GB VRAM; raise if you have 16GB+ VRAM)
   MAX_FILE_CHARS=15000
   MAX_WEB_CHARS=4500
   MAX_TOKENS_CHAT=4096
   MAX_TOKENS_THINK=6144
   TIMEOUT_CHAT_SECONDS=300
   TIMEOUT_THINK_SECONDS=600
   REPLY_CHAIN_LIMIT=10
   MAX_TEXT_FILE_CHARS=4000
   ALLOWED_FILE_EXTS=.py,.txt,.js,.json,.html,.css,.bat,.sh,.md,.csv,.log

   # Weather Settings (leave DEFAULT_COORDS blank to look up DEFAULT_LOCATION automatically)
   DEFAULT_LOCATION="Rome, Italy"
   DEFAULT_COORDS=41.9028,12.4964

   # Local AI Engine Settings
   COLIBRI_URL=http://127.0.0.1:8001/v1
   COLIBRI_API_KEY=local
   MODEL_ID=qwen3.6-colibri
   # Exact folder path to your downloaded Colibri model (required when AUTO_START_COLIBRI=true)
   COLIBRI_MODEL_PATH=~\colibri-models\qwen36-35b

   OLLAMA_URL=http://127.0.0.1:11434
   VISION_MODEL=gemma4:e2b
   ```

4. **Enable Message Content Intent:**
   In the [Discord Developer Portal](https://discord.com "Discord Developer Portal"), select your bot -> **Bot** -> enable **Message Content Intent** -> Save Changes.

5. **Run the bot:**
   ```bash
   python bot.py
   ```

---

## Bot Commands

### 💬 Chat, Search & Reminders

| Command | Description |
| :--- | :--- |
| `!search <question>` | Force a live web search right now |
| `!open <url> [question]` | Fetch and summarize or ask questions about a webpage |
| `!remind <time> <note>` | DM you a reminder (e.g., `!remind 30m laundry` or `!remind me in 5 min to check oven`) |
| `!remind private <time> <note>` | Create a private reminder in a server channel (deletes your command & confirms via DM) |
| `!reminders` | List your pending reminders sorted soonest-first with countdowns (sent via DM in servers) |
| `!remind cancel` | Cancel one of your pending reminders from a numbered DM menu |
| `!reminders clear` | Clear all of your own pending reminders at once |
| `!think` | Toggle AI thinking mode for the current channel (`ON` / `OFF`, persists across restarts) |
| `!web` | Cycle web search mode for the current channel (`AUTO` / `ON` / `OFF`, persists across restarts) |

### 🧠 Memory & Cleanup

| Command | Description |
| :--- | :--- |
| `!memory` | View current channel history count and active mode toggles |
| `!clear` | Clear AI memory for the current channel/DM (keeps Discord messages) |
| `!deletechat` | Clear AI memory and delete bot messages in the current channel/DM |

### 🖥️ Colibri & Ollama Server Control *(Stop & Ollama Controls Owner Only)*

| Command | Description |
| :--- | :--- |
| `!colibri` | Check if Colibri is online and listening on its configured port |
| `!colibri start` | Launch Colibri directly with your configured `COLIBRI_MODEL_PATH` and port if it is offline |
| `!colibri stop` | Shut down Colibri immediately to free up GPU VRAM and RAM |
| `!ollama` | Check if Ollama is online and view loaded models |
| `!ollama start` | Launch the local Ollama server (`ollama serve`) in the background |
| `!ollama stop` | Shut down the bot-managed Ollama server process to free RAM and VRAM |
| `!ollama unload` | Unload the configured Ollama vision model from memory without stopping the Ollama server |

### 📊 Hardware, Diagnostics & Bot Info

| Command | Description |
| :--- | :--- |
| `!vram` | Check live dedicated GPU VRAM, system RAM, and active models |
| `!ps` | Check which models Ollama currently has loaded in VRAM |
| `!stats` | View session uptime and lifetime usage totals |
| `!errors` / `!logs` | View recent `error.log` entries (`!errors file` to download, `!errors clear` to wipe) |
| `!ping` | Check if the Discord bot is online and view latency |
| `!help` | Show all available commands and current build info |
| `!version` | Show current bot version and build |
| `!readme` | Get a direct link to the full GitHub README and setup guide |


## Troubleshooting

* **Web search (`!search` or `AUTO`) returns 0 results:** DuckDuckGo periodically updates its web endpoints. Update the `ddgs` package inside your Pinokio/Python environment to fix it:
  ```bash
  pip install -U ddgs
  ```
* **Bot fails on startup with `Missing discord_token.env`:** Make sure you copied `discord_token.env.example` to `discord_token.env` in the same folder as `bot.py`.
* **Bot ignores your messages:** Double-check that **Message Content Intent** is enabled in the Discord Developer Portal and that `MY_USER_ID` matches your numeric Discord User ID.
* **Opening `.txt` or `.py` attachments on Android:** If Discord's in-app viewer fails to open downloaded text or code files on Android, open **Discord Settings → Web Browser** and disable the in-app browser (or open the downloaded file from your phone's **Files / Downloads** folder using Chrome or a text editor).

## Credits
Created by **Michael Borody ([@Swizzlerz](https://github.com/swizzlerz))** — for local AI workflows using **[Colibri](https://github.com/JustVugg/colibri)** (by JustVugg), **[Ollama](https://ollama.com)**, **Qwen**, and **Gemma**.

Follow on **X ([@Swizzlerz](https://x.com/swizzlerz))**

Developed primarily with assistance from **Google Gemini**, with additional code reviews, testing, and edits by **Microsoft Copilot**, **Claude**, and **Qwen**.

Special thanks to **Tad Adams ([@DeadlySinSeven](https://github.com/DeadlySinSeven))** for independent software QA testing, edge-case analysis, and reproducible bug reports.
