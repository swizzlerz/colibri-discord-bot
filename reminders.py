import asyncio
import json
import os
import time
import discord
from config import MY_USER_ID, REMINDERS_PATH
from utils import log_error

_REMINDER_LOCK = asyncio.Lock()
_reminder_tasks = {}

def _delivered_log_path():
    return REMINDERS_PATH + ".delivered"

def _load_delivered_ids():
    path = _delivered_log_path()
    if not os.path.exists(path):
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}
    except Exception:
        return set()

def _record_delivered_id(reminder_id):
    try:
        with open(_delivered_log_path(), "a", encoding="utf-8") as f:
            f.write(f"{reminder_id}\n")
    except Exception:
        log_error("Reminder Delivered Marker Error", f"ID: {reminder_id}")

def _load_reminders():
    if not os.path.exists(REMINDERS_PATH):
        return []
    delivered = _load_delivered_ids()
    try:
        with open(REMINDERS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [
            r for r in data
            if isinstance(r, dict) and {"id", "due_at", "label", "text"} <= r.keys()
            and isinstance(r["due_at"], (int, float))
            and r["id"] not in delivered
        ]
    except Exception:
        log_error("Reminders Load Error")
        try:
            os.replace(REMINDERS_PATH, REMINDERS_PATH + ".bad.tmp")
        except OSError:
            pass
        return []

def _save_reminders(items):
    try:
        with open(REMINDERS_PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)
        os.replace(REMINDERS_PATH + ".tmp", REMINDERS_PATH)
        return True
    except Exception:
        log_error("Reminders Save Error")
        return False

async def _run_reminder_timer(bot, reminder):
    try:
        delay = reminder["due_at"] - time.time()
        if delay > 0:
            await asyncio.sleep(delay)
        while True:
            try:
                user = await bot.fetch_user(reminder.get("user_id", MY_USER_ID))
                await user.send(f"🔔 **Reminder ({reminder['label']} ago):** {reminder['text'][:1900]}")
                break
            except (discord.Forbidden, discord.NotFound):
                log_error("Reminder DM Blocked or User Not Found")
                break
            except Exception:
                log_error("Reminder DM Failed (retrying in 60s)")
                await asyncio.sleep(60)
        async with _REMINDER_LOCK:
            items = [r for r in _load_reminders() if r.get("id") != reminder["id"]]
            if not _save_reminders(items):
                _record_delivered_id(reminder["id"])
                log_error(
                    "Reminder Cleanup Warning",
                    f"Delivered reminder {reminder['id']} but failed to update reminders.json; recorded fallback marker.",
                    level="WARNING",
                )
    finally:
        current = asyncio.current_task()
        entry = _reminder_tasks.get(reminder["id"])
        if entry and entry[1] is current:
            _reminder_tasks.pop(reminder["id"], None)

def _schedule_reminder(bot, reminder):
    old = _reminder_tasks.get(reminder["id"])
    if old and not old[1].done():
        if old[0] is bot:
            return
        old[1].cancel()
    _reminder_tasks[reminder["id"]] = (bot, asyncio.create_task(_run_reminder_timer(bot, reminder)))

def restore_pending_reminders(bot):
    items = _load_reminders()
    for r in items:
        _schedule_reminder(bot, r)
    if items:
        print(f"Restored {len(items)} pending reminder(s) from reminders.json")
