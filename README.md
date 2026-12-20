# Colibri Discord Companion ( v0.9.2-beta )

[![Install with Pinokio](https://img.shields.io/badge/Install%20with-Pinokio-blueviolet?style=for-the-badge
)](https://pinokio.co/apps/github-com-swizzlerz-colibri-discord-bot)

A lightweight, 7-file Python Discord bot that connects your private Discord server or DMs to your local **Colibri** AI server and **Ollama** vision models on Windows (built to run cleanly inside **Pinokio**).

## Features

* **Local AI Chat (`Colibri`):** Routes messages to your local OpenAI-compatible Colibri server (`qwen3.6-colibri`) with toggleable thinking spoilers (`!think`).
* **Local Vision (`Ollama`):** Attach up to 2 images to analyze them with `gemma4:e2b` (auto-unloads from VRAM after 5 minutes).
* **Smart VRAM Management:** Monitor live GPU VRAM and system RAM (`!vram`), check loaded Ollama models (`!ps`), manually unload Colibri (`!stop`), or let the background watcher auto-unload Colibri after inactivity (`IDLE_UNLOAD_MINUTES`).
* **Live Web Search & Weather:** Automatic or manual (`!search`) DuckDuckGo web search, webpage summarization (`!open <url>`), and live weather lookups via `wttr.in` with automatic fallback to `Open-Meteo`.
* **Persistent Reminders & Stats:** Natural-language reminders (`!remind me in 30m to check laundry`) and session/lifetime usage stats (`!stats`) saved locally to JSON files so they survive bot restarts.
* **File Attachments:** Drop `.txt`, `.py`, `.json`, `.md`, `.log`, `.csv`, `.bat`, or `.js` files directly into chat for analysis.
* **Single-User Security:** Locked strictly to your `MY_USER_ID`, blocks local/private network SSRF URLs, and wraps web/file inputs in untrusted data tags.

---

## Project Structure

### Part 1: Core Discord Bot (7 Python Files)
```text
colibri-discord-bot/
├── bot.py                      # Discord client, message routing, & idle VRAM watcher
├── commands.py                 # All !commands & persistent reminder timers
├── ai_engin.py                 # Colibri chat API, Ollama vision API, & GPU/VRAM checks
├── web_tools.py                # DuckDuckGo search, URL reader, & live weather
├── memory.py                   # Per-channel chat history, mode toggles, & stats.json
├── config.py                   # Environment loader, constants, & system prompt
├── utils.py                    # Rotating error.log handler & tag sanitizer
├── discord_token.env.example   # Safe configuration template
├── .gitignore                  # Prevents secrets and runtime files from uploading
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
5. Click **Edit Config** in the left sidebar to open `discord_token.env`, fill in your `DISCORD_TOKEN`, `MY_USER_ID`, and `COLIBRI_DIR` path, and save the file.
6. Make sure **Message Content Intent** is enabled for your bot in the [Discord Developer Portal](https://discord.com "Discord Developer Portal") (**Bot** -> **Message Content Intent** -> **Save Changes**).
7. Click **Start Bot** to launch the companion.

*(To pull future updates from GitHub without overwriting your saved config, stop the bot and click **Update** in the Pinokio sidebar.)*

## Manual Setup (Windows)

1. **Install Python dependencies:**
   Open a terminal in the project folder and run:
   ```bash
   pip install -r requirements.txt
   ```

2. **Create your config file:**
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

   # Weather Settings (leave DEFAULT_COORDS blank to look up DEFAULT_LOCATION automatically)
   DEFAULT_LOCATION="Rome, Italy"
   DEFAULT_COORDS=41.9028,12.4964

   # Local AI Engine Settings
   COLIBRI_URL=http://127.0.0.1:8001/v1
   COLIBRI_API_KEY=local
   MODEL_ID=qwen3.6-colibri

   OLLAMA_URL=http://127.0.0.1:11434
   VISION_MODEL=gemma4:e2b
   ```

3. **Enable Message Content Intent:**
   In the [Discord Developer Portal](https://discord.com/developers/applications "Discord Developer Portal"), select your bot -> **Bot** -> enable **Message Content Intent** -> Save Changes.

4. **Run the bot:**
   ```bash
   python bot.py
   ```

---

## Bot Commands

| Command | Description |
| :--- | :--- |
| `!help` | Show all available commands and current build info |
| `!ping` | Check if the Discord bot is online and view latency |
| `!status` | Check if Colibri is online and listening on its configured port |
| `!start` | Launch Colibri (`START-HERE.bat`) on your PC if it is offline |
| `!stop` | Shut down Colibri immediately to free up GPU VRAM and RAM |
| `!vram` | Check live dedicated GPU VRAM, system RAM, and active models |
| `!ps` | Check which models Ollama currently has loaded in VRAM |
| `!vision` / `!unload` | Immediately unload the Ollama vision model from VRAM |
| `!think` | Toggle Qwen's thinking spoiler mode for the current channel (`ON` / `OFF`) |
| `!web` | Cycle web search mode for the current channel (`AUTO` / `ON` / `OFF`) |
| `!search <question>` | Force a live web search right now |
| `!open <url> [question]` | Fetch and summarize or ask questions about a webpage |
| `!remind <time> <note>` | DM you a reminder (e.g., `!remind 30m laundry` or `!remind me in 5 min to check oven`) |
| `!memory` | View current channel history count and active mode toggles |
| `!stats` | View session uptime and lifetime usage totals |
| `!clear` | Clear AI memory for the current channel/DM (keeps Discord messages) |
| `!deletechat` | Clear AI memory and delete bot messages in the current channel/DM |
| `!errors` / `!logs` | View recent `error.log` entries (`!errors file` to download, `!errors clear` to wipe) |

---

## Troubleshooting

* **Web search (`!search` or `AUTO`) returns 0 results:** DuckDuckGo periodically updates its web endpoints. Update the `ddgs` package inside your Pinokio/Python environment to fix it:
  ```bash
  pip install -U ddgs
  ```
* **Bot fails on startup with `Missing discord_token.env`:** Make sure you copied `discord_token.env.example` to `discord_token.env` in the same folder as `bot.py`.
* **Bot ignores your messages:** Double-check that **Message Content Intent** is enabled in the Discord Developer Portal and that `MY_USER_ID` matches your numeric Discord User ID.

## Credits

Created by **Swizzlerz** for local AI workflows using **Colibri**, **Ollama**, **Qwen**, and **Gemma**. Developed primarily with assistance from **Google Gemini**, with additional code reviews and edits by **Microsoft Copilot** and **Claude**.

Special thanks to **Tad Adams (DeadlySinSeven)** for independent software QA testing, edge-case analysis, and reproducible bug reports.
