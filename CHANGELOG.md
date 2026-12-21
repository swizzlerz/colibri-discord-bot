# Changelog

All notable changes to **Colibri Discord Companion** are documented here.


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
