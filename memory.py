import asyncio
import json
import os
import threading
import time
from config import SYSTEM_PROMPT, MAX_HISTORY, STATS_PATH

STARTED_AT = time.monotonic()

DEFAULT_STATS = {
    "messages": 0,
    "ai_calls": 0,
    "vision_calls": 0,
    "web_searches": 0,
    "weather_calls": 0,
}

def load_stats():
    stats = DEFAULT_STATS.copy()
    if os.path.exists(STATS_PATH):
        try:
            with open(STATS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for k in DEFAULT_STATS:
                    stats[k] = int(saved.get(k, 0))
        except Exception:
            pass
    return stats

_STATS_LOCK = threading.Lock()

def bump_stat(key, amount=1):
    with _STATS_LOCK:
        stats = load_stats()
        stats[key] = stats.get(key, 0) + amount
        try:
            with open(STATS_PATH + ".tmp", "w", encoding="utf-8") as f:
                json.dump(stats, f, indent=2)
            os.replace(STATS_PATH + ".tmp", STATS_PATH)
        except Exception:
            pass
        return stats
chat_histories = {}
channel_settings = {}
channel_locks = {}
history_message_ids = {}  # channel_id -> {Discord message id: its chat_history entry}
MAX_CHANNELS = 1000

def get_chat_history(channel_id):
    if channel_id not in chat_histories:
        if len(chat_histories) >= MAX_CHANNELS:
            oldest_key = next(iter(chat_histories))
            chat_histories.pop(oldest_key, None)
            channel_settings.pop(oldest_key, None)
            channel_locks.pop(oldest_key, None)
            history_message_ids.pop(oldest_key, None)
        chat_histories[channel_id] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
    return chat_histories[channel_id]

def get_channel_settings(channel_id):
    if channel_id not in channel_settings:
        channel_settings[channel_id] = {"web": "auto", "think": False}
    return channel_settings[channel_id]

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