# Changelog

All notable changes to **Colibri Discord Companion** are documented here.

## [0.9.4.3-beta] - 2026-12-31

### Added
- **`!reminders` / `!reminders list` (`!remind list`):** View your pending reminders as a clean per-user numbered list (`1, 2, 3...`) sorted soonest-first with nearest-minute countdowns and word-safe 60-character text trimming (without exposing internal hex IDs); automatically routes your list privately via DM when used in a server channel (`reminder_actions.py`, `reminders.py`, `commands.py`).
- **`!remind private` / `!remind dm`:** Create private reminders in shared server channels—automatically deletes your command message (or clearly warns you if `Manage Messages` permission is missing), masks private reminder text in terminal logs, omits reminder notes when cancelling in servers, and sends confirmations straight to your DMs (`reminders.py`, `bot.py`, `commands.py`).
- **Interactive Numbered DM Cancel (`!remind cancel`) & `!reminders clear`:** Run `!remind cancel` in DMs to pick one or more reminders by number (with cross-user protection and stale-list ID snapshots), or run `!reminders clear` (`!reminder clear`) to wipe all of your own pending reminders while keeping other users' reminders isolated (`reminders.py`, `commands.py`).
- **Persistent Channel Toggles:** Per-channel `!think` and `!web` settings now save atomically to `channel_prefs.json` (anchored to the bot's install directory) and survive bot restarts, with clear warnings if a disk write fails (`channel_prefs.py`, `memory.py`, `commands.py`, `config.py`).
- **AI Command Awareness:** Taught Qwen what commands **Colibri Discord Companion** supports—with explicit behavior descriptions for `!think`, `!memory`, `!clear`, and `!deletechat`—so plain-text requests suggest the exact `!` command instead of guessing or giving generic assistant refusals (`config.py`).
- **`!version` & `!readme`:** Quickly display the running `BOT_VERSION` and `BOT_BUILD` (`!version`) or get a direct link to the full GitHub README and setup guide (`!readme`, `!docs`, `!guide`) (`commands.py`, `config.py`).


### Fixed & Improved (QA Audit & Hardening, Special Thanks to Tad)
- **Single-Instance Startup Guard:** Added an OS-level lock file (`bot.lock`) on startup so a second copy of `bot.py` cannot launch in the same directory and conflict with active reminders or Discord sessions (`bot.py`).
- **Startup & Windows Process Quoting:** Fixed `cmd /s /c` quoting when launching Colibri paths containing spaces, improved duplicate-launch protection while an active Colibri engine process is still starting up, and downgraded a missing `COLIBRI_MODEL_PATH` at boot from a startup crash to a clean warning (`ai_engin.py`, `system_commands.py`, `config.py`).
- **Transient File-Lock & Corruption Recovery:** Improved protection against data loss or unsaved toggle overwrites during temporary Windows file-lock and write failures on `reminders.json`, `channel_prefs.json`, and `stats.json`, preserved unique timestamped `.bad.<ms>.tmp` backups for damaged files, and added automatic startup retry if `reminders.json` is temporarily locked (`reminders.py`, `channel_prefs.py`, `memory.py`).
- **Reminder Validation & ID Safety:** Added strict validation for `user_id` and `due_at` values, normalized numeric reminder IDs to strings so legacy entries match the delivery log and cancellation commands properly, guarded against duplicate reminder IDs, and preserved malformed entries in `reminders.json.incomplete.tmp` (`reminders.py`).
- **Smarter File & Snippet Extraction:** Fixed plain-text `"save as notes.txt"` / `"save notes.txt"` requests so they attach `.txt` files reliably while keeping `"summarize this text file"`, mentioned input filenames, and short unlabelled snippets inline in chat (`utils.py`).
- **Help Formatting Fix:** Fixed a string escape warning and updated the `!help` reminder cancel description (`commands.py`).


## [0.9.4.2-beta] - 2026-12-29

### Added

- **Automatic `.env` Config Sync (`config.py`):** Added `_sync_missing_env_keys()` on startup so existing users pulling updates via Pinokio or `git pull` automatically receive new settings (such as `COLIBRI_MODEL_PATH`) appended to `discord_token.env` without overwriting their saved tokens or configuration.


## [0.9.4.1-beta] - 2026-12-29

### Added

- **Direct Model-Path Launch (`config.py`, `ai_engin.py`, `discord_token.env.example`):** Added `COLIBRI_MODEL_PATH` (with automatic `~` and environment variable expansion plus startup folder validation when `AUTO_START_COLIBRI=true`) and `_find_colibri_exe()` so auto-start and `!colibri start` launch `colibri serve --model <path> --port <port>` directly without hanging on Colibri's interactive setup wizard.

### Changed

- **Cleaner Console Attachment Logging (`bot.py`):** Simplified `[MSG]` terminal logs to show `type=default` / `type=reply` and list attached filenames (`files=[...]`) when images or files are uploaded.
- **Setup & Version Documentation (`README.md`):** Added guidance to launch and verify Colibri standalone first so users can confirm their model and hardware settings before connecting the Discord bot, and documented verified Colibri (`v2.5.0`) and Ollama (`v0.40.26`) versions.

## [0.9.4-beta] - 2026-12-23

### Added

- **Smart Code & Long-Text File Attachments (`utils.py`, `ai_engin.py`):** Automatically extracts all fenced code blocks (`.py`, `.js`, `.ts`, `.json`, `.html`, `.css`, `.bat`, `.sh`, `.ps1`, `.yml`, `.md`, `.sql`, `.xml`, `.csv`, etc.) into downloadable, topic-named files while keeping normal explanations inline in Discord chat. Explicit `.txt` requests or plain-text replies over `MAX_TEXT_FILE_CHARS` (4,000 chars) are saved to named `.txt` files.
- **Reply-Chain Context & Attachment Memory (`ai_engin.py`, `memory.py`):** Replying to an earlier message walks backwards up `message.reference` (up to `REPLY_CHAIN_LIMIT` messages in the same channel) to rebuild conversation context across restarts, automatically reading attached code/text files inside the chain while deduplicating messages already in RAM.
- **Forwarded Message & File Support (`bot.py`):** Extracts text, images, and supported file attachments from forwarded Discord messages (`message.message_snapshots`).
- **Configurable Token, Timeout & Attachment Limits (`config.py`, `discord_token.env.example`):** Added `MAX_TOKENS_CHAT` (4096), `MAX_TOKENS_THINK` (6144), `TIMEOUT_CHAT_SECONDS` (300), `TIMEOUT_THINK_SECONDS` (600), `REPLY_CHAIN_LIMIT` (10), `MAX_TEXT_FILE_CHARS` (4000), and `ALLOWED_FILE_EXTS` with safe fallback defaults.

### Changed

- **Readable Mobile Message Splitting (`utils.py`, `ai_engin.py`):** Replaced generic `reply.txt` dumps with paragraph/sentence-aware message splitting (~1,900 chars per part) that safely closes and reopens multi-part code fences when needed.
- **Approved-User Colibri Start (`commands.py`):** Allowed approved non-owner users in `ALLOWED_USER_IDS` to run `!colibri start` when Colibri is offline, while keeping `!colibri stop` and all `!ollama` controls restricted to the bot owner.

### Fixed

- **Colibri Start/Stop Concurrency Lock (`system_commands.py`):** Added `_COLIBRI_LOCK` and tracked `_colibri_notify_task` cancellation on `!colibri start` and `!colibri stop` so rapid duplicate commands cannot spawn multiple Colibri windows or overlapping readiness notifications.
- **DNS Rebinding Protection (`web_tools.py`):** Added socket-level peer IP validation (`SafeHTTP` / `SafeHTTPS`) to prevent mid-request DNS rebinding to local/private networks.
- **Owner Command Prefix & Command Matching (`commands.py`):** Fixed prefix matching so compact commands like `!colibristop` or `!ollamastop` cannot bypass owner restrictions, and prevented arguments like `!website ideas` from toggling `!web`.
- **Idle Watcher Manual-Launch Reset (`bot.py`):** Tracked `was_online` transitions so manually launching Colibri on the host PC resets its inactivity timer instead of immediately auto-stopping.
- **Weather Intent & Accented City Lookups (`bot.py`, `weather.py`):** Prevented general cooking/hardware temperature questions from triggering weather lookups and fixed Unicode city parsing (e.g., `Montréal`, `St. John's`).
- **Windows Reserved & Module Collision Filenames (`utils.py`):** Blocked Windows reserved device names (`con`, `nul`, `aux`, etc.) and prevented generated scripts from naming themselves `discord.py`.


## [0.9.3.1-beta] - 2026-12-21

### Fixed

- **Colibri Start/Stop Concurrency Lock (`system_commands.py`):** Added `_COLIBRI_LOCK` and tracked `_colibri_notify_task` cancellation on `!colibri start` and `!colibri stop` so rapid duplicate commands cannot spawn multiple Colibri windows or overlapping readiness notifications.


## [0.9.3-beta] - 2026-12-20

### Added

- **Remote Ollama Control (`!ollama`):** Added `!ollama`, `!ollama start`, `!ollama stop`, and `!ollama unload` so Ollama can be checked, launched in the background, stopped cleanly by tracked PID, or unloaded from VRAM directly from Discord.

### Changed

- **Unified Server Control Commands:** Replaced `!status`, `!start`, and `!stop` with `!colibri`, `!colibri start`, and `!colibri stop`, and replaced `!vision` and `!unload` with `!ollama unload` for clearer, consistent server management.
- Split the codebase into focused modules for easier maintenance:
  - `reminders.py`: Reminder storage, fallback markers, and timer loops.
  - `system_commands.py`: Unified server and hardware management commands (`!colibri`, `!ollama`, `!vram`, `!ps`, `!stats`, `!errors`).
  - `weather.py`: Live weather lookups (`wttr.in` + `Open-Meteo`).
  - `ollama_vision.py`: Ollama server lifecycle, image analysis, and VRAM status checks.
  - `version.py`: Isolated bot version and build metadata.


## [0.9.2-beta] - 2026-12-20

### Fixed

- **Relative HTTP Redirects (`web_tools.py`):** Resolved relative redirect paths via `urllib.parse.urljoin` before SSRF public-IP validation so `!open` works reliably on sites using relative redirect headers while continuing to block private/local addresses.
- **Reminder Error Handling (`commands.py`):** Prevented infinite 60-second retry loops when Discord returns `discord.NotFound` for an invalid or deleted user ID.
- **Async Cleanup & Vision Timeout (`ai_engin.py`):** Properly awaited cancelled slow-request notifier tasks in `ask_colibri` and added a hard asyncio timeout guard around Ollama vision requests.

### Added

- **Startup Coordinate Validation (`config.py`):** Added format and latitude/longitude range validation (`-90..90`, `-180..180`) for `DEFAULT_COORDS` on startup.

## [0.9.1-beta] - 2026-12-19

### Fixed

- **Windows Process Tree Cleanup (`ai_engin.py`):** Ensured Colibri server process trees terminate cleanly on `!stop` and idle auto-unload without leaving orphaned terminal windows open.
- **Prompt Injection Defense (`utils.py`):** Hardened untrusted content tag stripping with iterative sanitization.
