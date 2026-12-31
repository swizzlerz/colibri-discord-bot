import os
import urllib.parse
from version import BOT_VERSION as BOT_VERSION, BOT_BUILD as BOT_BUILD

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, "discord_token.env")

def _sync_missing_env_keys(env_path, example_path):
    if not os.path.exists(example_path):
        return
    with open(env_path, "r", encoding="utf-8-sig") as f:
        existing_lines = f.readlines()
    existing_keys = set()
    for line in existing_lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            existing_keys.add(s.split("=", 1)[0].strip())

    additions = []
    pending_comments = []
    with open(example_path, "r", encoding="utf-8-sig") as f:
        for raw_line in f:
            s = raw_line.strip()
            if not s:
                pending_comments.clear()
                continue
            if s.startswith("#"):
                if not s.startswith("# ---"):
                    pending_comments.append(raw_line.rstrip("\r\n"))
                continue
            if "=" not in s:
                pending_comments.clear()
                continue
            key = s.split("=", 1)[0].strip()
            if key not in existing_keys:
                additions.extend(pending_comments)
                additions.append(raw_line.rstrip("\r\n"))
                existing_keys.add(key)
            pending_comments.clear()

    if additions:
        prefix = "\n" if existing_lines and not existing_lines[-1].endswith("\n") else ""
        with open(env_path, "a", encoding="utf-8") as f:
            f.write(prefix + "\n# --- Added automatically from discord_token.env.example ---\n")
            f.write("\n".join(additions) + "\n")
        added_names = [line.split("=", 1)[0].strip() for line in additions if not line.lstrip().startswith("#") and "=" in line]
        print(f"Updated discord_token.env with new setting(s): {', '.join(added_names)}")

def _load_env(path):
    if not os.path.exists(path):
        raise RuntimeError(
            "Missing discord_token.env! Copy discord_token.env.example to discord_token.env and fill in your settings."
        )
    _sync_missing_env_keys(path, os.path.join(BASE_DIR, "discord_token.env.example"))
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

_load_env(ENV_PATH)

def _require_env(key):
    val = (os.getenv(key) or "").strip()
    if not val:
        raise RuntimeError(f"Missing required setting '{key}' in discord_token.env!")
    return val

# --- LOADED STRICTLY FROM discord_token.env ---
DISCORD_TOKEN = _require_env("DISCORD_TOKEN")
try:
    ALLOWED_USER_IDS = tuple(
        int(uid.strip()) for uid in _require_env("MY_USER_ID").split(",") if uid.strip()
    )
    if not ALLOWED_USER_IDS:
        raise ValueError
    MY_USER_ID = ALLOWED_USER_IDS[0]
except ValueError:
    raise RuntimeError("MY_USER_ID in discord_token.env must be a valid numeric Discord ID (or comma-separated IDs).")
COLIBRI_DIR = os.path.abspath(_require_env("COLIBRI_DIR"))
AUTO_START_COLIBRI = _require_env("AUTO_START_COLIBRI").lower() in ("1", "true", "yes", "on")
def _safe_int(key, default, minimum=0):
    raw = (os.getenv(key) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        print(f"⚠️ Invalid {key}={raw!r} in discord_token.env; using default {default}.")
        return default

IDLE_UNLOAD_MINUTES = _safe_int("IDLE_UNLOAD_MINUTES", 30, minimum=0)
MAX_HISTORY = _safe_int("MAX_HISTORY", 10, minimum=2)
MAX_FILE_CHARS = _safe_int("MAX_FILE_CHARS", 15000, minimum=1000)
MAX_WEB_CHARS = _safe_int("MAX_WEB_CHARS", 4500, minimum=1000)
MAX_TOKENS_CHAT = _safe_int("MAX_TOKENS_CHAT", 4096, minimum=512)
MAX_TOKENS_THINK = _safe_int("MAX_TOKENS_THINK", 6144, minimum=1024)
TIMEOUT_CHAT_SECONDS = _safe_int("TIMEOUT_CHAT_SECONDS", 300, minimum=30)
TIMEOUT_THINK_SECONDS = _safe_int("TIMEOUT_THINK_SECONDS", 600, minimum=60)
REPLY_CHAIN_LIMIT = _safe_int("REPLY_CHAIN_LIMIT", 10, minimum=0)
MAX_TEXT_FILE_CHARS = _safe_int("MAX_TEXT_FILE_CHARS", 4000, minimum=1900)
ALLOWED_FILE_EXTS = tuple(
    ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
    for ext in (os.getenv("ALLOWED_FILE_EXTS") or ".py,.txt,.js,.json,.html,.css,.bat,.sh,.md,.csv,.log").split(",")
    if ext.strip()
)

# Weather location (DEFAULT_COORDS can stay blank for automatic city lookup)
DEFAULT_LOCATION = _require_env("DEFAULT_LOCATION")
DEFAULT_COORDS = (os.getenv("DEFAULT_COORDS") or "").strip()
if DEFAULT_COORDS:
    try:
        _lat_str, _lon_str = [p.strip() for p in DEFAULT_COORDS.split(",", 1)]
        _lat, _lon = float(_lat_str), float(_lon_str)
        if not (-90 <= _lat <= 90 and -180 <= _lon <= 180):
            raise ValueError("out of range")
    except ValueError:
        raise RuntimeError(f"Invalid DEFAULT_COORDS={DEFAULT_COORDS!r} in discord_token.env! Expected 'lat,lon' (-90..90, -180..180).")


# Local AI Engine Settings
COLIBRI_URL = _require_env("COLIBRI_URL").rstrip("/")
_parsed_colibri = urllib.parse.urlparse(COLIBRI_URL)
if _parsed_colibri.scheme not in ("http", "https") or not _parsed_colibri.hostname:
    raise RuntimeError(f"Invalid COLIBRI_URL={COLIBRI_URL!r} in discord_token.env! Expected http://... or https://...")
COLIBRI_HOST = (_parsed_colibri.hostname or "").lower()
COLIBRI_PORT = _parsed_colibri.port or (443 if _parsed_colibri.scheme == "https" else 80)
COLIBRI_API_KEY = _require_env("COLIBRI_API_KEY")
MODEL_ID = _require_env("MODEL_ID")
_raw_model_path = (
    _require_env("COLIBRI_MODEL_PATH")
    if AUTO_START_COLIBRI
    else (os.getenv("COLIBRI_MODEL_PATH") or "").strip()
)
COLIBRI_MODEL_PATH = (
    os.path.abspath(os.path.expanduser(os.path.expandvars(_raw_model_path)))
    if _raw_model_path
    else ""
)
if AUTO_START_COLIBRI and not os.path.isdir(COLIBRI_MODEL_PATH):
    print(
        f"WARNING: COLIBRI_MODEL_PATH folder not found: {COLIBRI_MODEL_PATH!r}. Colibri will not start automatically. "
        "Update COLIBRI_MODEL_PATH in discord_token.env to your downloaded model folder, then restart the bot."
    )
    AUTO_START_COLIBRI = False

OLLAMA_URL = _require_env("OLLAMA_URL").rstrip("/")

VISION_MODEL = _require_env("VISION_MODEL")
# ----------------------------------------------

ERROR_LOG_PATH = os.path.join(BASE_DIR, "error.log")
REMINDERS_PATH = os.path.join(BASE_DIR, "reminders.json")
STATS_PATH = os.path.join(BASE_DIR, "stats.json")
CHANNEL_PREFS_PATH = os.path.join(BASE_DIR, "channel_prefs.json")

SYSTEM_PROMPT = (
    "You are a helpful AI assistant running locally inside the Discord bot Colibri Discord Companion. "
    "Be concise and accurate. You cannot run Discord commands yourself—when asked to perform a bot action without '!', "
    "tell the user the exact command instead of pretending you ran it:\n"
    "- Reminders (offline): `!remind <time> <note>`, `!remind private <time> <note>`, `!reminders`, `!remind cancel` (numbered DM menu), `!reminders clear`\n"
    "- Web: `!search <question>`, `!open <url> [question]`, `!web`\n"
    "- Memory & Modes: `!think` (toggle reasoning), `!memory` (show current chat memory usage; does not save facts), `!clear` (clear AI context), `!deletechat` (delete bot messages)\n"
    "- System: `!colibri [start|stop]`, `!ollama [start|stop|unload]`, `!vram`, `!ps`, `!stats`, `!errors`, `!ping`, `!version`, `!readme`, `!help`\n"
    "Put code and shell commands in fenced markdown code blocks (```lang ... ```)."
)


SEARCH_TRIGGERS = (
    "weather", "forecast", "forcast", "temperature", "news", "latest", "today", "today's", "todays", "breaking", "live",
    "tonight", "yesterday", "last game", "recent", "score", "scores", "price",
    "stock", "crypto", "current", "who won", "when was", "when is",
    "release date", "update", "2026", "2027", "search", "look up", "google"
)
