import asyncio
import json
import os
import threading
import time
import config
from channel_prefs import DEFAULT_PREFS_PATH, PrefsUnavailable, load_channel_prefs, save_channel_prefs
from config import SYSTEM_PROMPT, MAX_HISTORY, STATS_PATH
from utils import log_error

STARTED_AT = time.monotonic()

DEFAULT_STATS = {
    "messages": 0,
    "ai_calls": 0,
    "vision_calls": 0,
    "web_searches": 0,
    "weather_calls": 0,
}

def load_stats():
    try:
        return _read_stats()
    except OSError:
        return DEFAULT_STATS.copy()

def _read_stats():
    stats = DEFAULT_STATS.copy()
    try:
        with open(STATS_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k in DEFAULT_STATS:
                stats[k] = int(saved.get(k, 0))
    except FileNotFoundError:
        pass
    except OSError:
        raise
    except Exception:
        try:
            os.replace(STATS_PATH, f"{STATS_PATH}.bad.{int(time.time() * 1000)}.tmp")
        except OSError:
            raise
    return stats

_STATS_LOCK = threading.Lock()

def bump_stat(key, amount=1):
    with _STATS_LOCK:
        try:
            stats = _read_stats()
        except OSError:
            return load_stats()  # Can't read the totals right now, so don't overwrite them
        stats[key] = stats.get(key, 0) + amount
        try:
            with open(STATS_PATH + ".tmp", "w", encoding="utf-8") as f:
                json.dump(stats, f, indent=2)
            os.replace(STATS_PATH + ".tmp", STATS_PATH)
        except Exception:
            pass
        return stats

chat_histories = {}
_PREFS_LOCK = threading.Lock()
CHANNEL_PREFS_PATH = getattr(config, "CHANNEL_PREFS_PATH", DEFAULT_PREFS_PATH)
channel_settings = {}
_prefs_loaded = False
_unsaved_changes = set()  # (channel_id, key) changed but not in the file yet
channel_locks = {}
history_message_ids = {}  # channel_id -> {Discord message id: its chat_history entry}
MAX_CHANNELS = 1000

def _sync_settings():
    """Load saved settings if that hasn't worked yet, then write any unsaved changes. Returns False if either fails."""
    global _prefs_loaded
    if not _prefs_loaded:
        try:
            saved = load_channel_prefs(CHANNEL_PREFS_PATH)
        except PrefsUnavailable:
            return False
        for channel_id, prefs in saved.items():
            settings = channel_settings.setdefault(channel_id, {"web": "auto", "think": False})
            settings.update((k, v) for k, v in prefs.items() if (channel_id, k) not in _unsaved_changes)
        _prefs_loaded = True
    if _unsaved_changes:
        if not save_channel_prefs(channel_settings, CHANNEL_PREFS_PATH):
            return False
        _unsaved_changes.clear()
    return True

if not _sync_settings():
    log_error("Channel Settings Read Error", f"Could not read {CHANNEL_PREFS_PATH}; trying again on the next message.")

def save_channel_settings(channel_id=None, key=None):
    with _PREFS_LOCK:
        _unsaved_changes.add((channel_id, key))
        saved = _sync_settings()
    if not saved:
        log_error("Channel Settings Save Error", f"Could not update {CHANNEL_PREFS_PATH}; trying again on the next message.")
    return saved

def get_channel_settings(channel_id):
    with _PREFS_LOCK:
        _sync_settings()
    if channel_id not in channel_settings:
        channel_settings[channel_id] = {"web": "auto", "think": False}
    return channel_settings[channel_id]

def get_chat_history(channel_id):
    if channel_id not in chat_histories:
        if len(chat_histories) >= MAX_CHANNELS:
            oldest_key = next(iter(chat_histories))
            chat_histories.pop(oldest_key, None)
            channel_locks.pop(oldest_key, None)
            history_message_ids.pop(oldest_key, None)
        chat_histories[channel_id] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
    return chat_histories[channel_id]

def get_channel_lock(channel_id):
    if channel_id not in channel_locks:
        channel_locks[channel_id] = asyncio.Lock()
    return channel_locks[channel_id]

def get_saved_messages(channel_id, chat_history):
    links = history_message_ids.get(channel_id, {})
    return {mid: entry for mid, entry in links.items() if any(entry is m for m in chat_history)}

def remember_message_ids(channel_id, chat_history, entry, message_ids):
    links = get_saved_messages(channel_id, chat_history)
    links.update((mid, entry) for mid in message_ids)
    history_message_ids[channel_id] = links

def trim_history(chat_history, keep=MAX_HISTORY):
    if len(chat_history) > keep + 1:
        chat_history[:] = [chat_history[0]] + chat_history[-keep:]
    while len(chat_history) > 1 and chat_history[1]["role"] != "user":
        del chat_history[1]
