import asyncio
import json
import os
import re
import time
import uuid
import discord
from datetime import datetime, timezone
from config import MY_USER_ID, REMINDERS_PATH
from reminder_actions import format_time_remaining, trim_reminder_text
from utils import log_error, split_message

_REMINDER_LOCK = asyncio.Lock()
_reminder_tasks = {}
_restore_retry_task = None
_delivered_ids = set()  # Sent since the bot started, in case neither file below can be updated
_pending_cancels = {}  # user_id -> {"expires": float, "ids": [str, ...]}
RESTORE_RETRY_SECONDS = 30

class RemindersUnavailable(Exception):
    """reminders.json exists but can't be read right now (e.g. another program has it open)."""

def _delivered_log_path():
    return REMINDERS_PATH + ".delivered"

def _load_delivered_ids():
    try:
        with open(_delivered_log_path(), "r", encoding="utf-8", errors="replace") as f:
            return {line.strip() for line in f if line.strip()} | _delivered_ids
    except FileNotFoundError:
        return set(_delivered_ids)
    except OSError as e:
        # Without this list, a reminder that was already sent could go out again.
        log_error("Reminder Delivered Marker Read Error")
        raise RemindersUnavailable from e

def _record_delivered_id(reminder_id):
    try:
        with open(_delivered_log_path(), "a", encoding="utf-8") as f:
            f.write(f"{reminder_id}\n")
    except Exception:
        log_error("Reminder Delivered Marker Error", f"ID: {reminder_id}")

def _is_complete(r):
    ok = (
        isinstance(r, dict)
        and isinstance(r.get("id"), (str, int)) and not isinstance(r.get("id"), bool)
        and "label" in r and isinstance(r.get("text"), str)
        and isinstance(r.get("due_at"), (int, float)) and not isinstance(r["due_at"], bool)
        and 0 <= r["due_at"] < 1e11  # Also rules out NaN and infinity
        and type(r.get("user_id")) is int and 0 < r["user_id"] < 2**63  # Never guess who a reminder belongs to
    )
    if ok:
        r["id"] = str(r["id"])
    return ok

def _keep_incomplete(entries):
    """Copy entries the bot can't use to a side file, because the next save drops them from reminders.json."""
    path = REMINDERS_PATH + ".incomplete.tmp"
    try:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                kept = set(f.read().split("\n"))
        except FileNotFoundError:
            kept = set()
        new = [line for line in (json.dumps(e) for e in entries) if line not in kept]
        if new:
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n".join(new) + "\n")
            log_error("Incomplete Reminder Skipped", f"{len(new)} copied to {path}", level="WARNING")
    except OSError as e:
        log_error("Incomplete Reminder Copy Error")
        raise RemindersUnavailable from e

def _new_reminder_id(items):
    """A short random ID that no pending or already sent reminder has."""
    used = {r["id"] for r in items} | _load_delivered_ids()
    base = reminder_id = uuid.uuid4().hex[:8]
    n = 2
    while reminder_id in used:
        reminder_id, n = f"{base}-{n}", n + 1
    return reminder_id

def _load_reminders():
    delivered = _load_delivered_ids()
    try:
        # Bytes let json work out the encoding (UTF-8 or UTF-16).
        with open(REMINDERS_PATH, "rb") as f:
            data = json.loads(f.read())
        if not isinstance(data, list):
            raise ValueError("reminders.json is not a list")
    except FileNotFoundError:
        return []
    except OSError as e:
        # The file may be fine, so leave it alone. Only a damaged file is moved aside below.
        log_error("Reminders Read Error")
        raise RemindersUnavailable from e
    except Exception:
        log_error("Reminders Load Error")
        try:
            os.replace(REMINDERS_PATH, f"{REMINDERS_PATH}.bad.{int(time.time() * 1000)}.tmp")
        except OSError as e:
            raise RemindersUnavailable from e  # Couldn't keep a copy, so don't let a save overwrite it
        return []

    incomplete = [r for r in data if not _is_complete(r)]
    if incomplete:
        _keep_incomplete(incomplete)
    return [r for r in data if _is_complete(r) and r["id"] not in delivered]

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
        _delivered_ids.add(reminder["id"])
        async with _REMINDER_LOCK:
            try:
                saved = _save_reminders([r for r in _load_reminders() if r.get("id") != reminder["id"]])
            except RemindersUnavailable:
                saved = False
            if saved:
                _delivered_ids.discard(reminder["id"])  # It's out of reminders.json, so the ID is free again
            else:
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

async def _retry_restore(bot):
    await asyncio.sleep(RESTORE_RETRY_SECONDS)
    if not bot.is_closed():
        restore_pending_reminders(bot)

def restore_pending_reminders(bot):
    global _restore_retry_task
    try:
        items = _load_reminders()
    except RemindersUnavailable:
        print(f"Couldn't read reminders.json; trying again in {RESTORE_RETRY_SECONDS} seconds.")
        _restore_retry_task = asyncio.create_task(_retry_restore(bot))
        return
    for r in items:
        _schedule_reminder(bot, r)
    if items:
        print(f"Restored {len(items)} pending reminder(s) from reminders.json")

async def handle_pending_reminder_cancel(message) -> bool:
    """In DMs, if the user just ran `!remind cancel` without an ID, treat their numbered reply as the selection."""
    if message.guild is not None:
        return False
    pending = _pending_cancels.get(message.author.id)
    if not pending:
        return False
    if time.monotonic() > pending["expires"]:
        _pending_cancels.pop(message.author.id, None)
        return False

    raw = message.content.strip().lower()
    if raw in ("cancel", "abort", "nevermind", "nvm", "stop", "none"):
        _pending_cancels.pop(message.author.id, None)
        await message.reply("❎ Cancelled reminder selection.")
        return True

    if not re.fullmatch(r"[\d\s,]+", raw):
        _pending_cancels.pop(message.author.id, None)
        return False

    nums = [int(n) for n in re.findall(r"\d+", raw)]
    ids = pending["ids"]
    if not nums or any(n < 1 or n > len(ids) for n in nums):
        await message.reply(f"⚠️ Select a number, or reply `cancel` to abort.")
        return True

    _pending_cancels.pop(message.author.id, None)
    selected_ids = list(dict.fromkeys(ids[n - 1] for n in nums))

    async with _REMINDER_LOCK:
        items = _load_reminders()
        to_cancel = [r for r in items if r.get("id") in selected_ids and r.get("user_id") == message.author.id]
        if not to_cancel:
            await message.reply("⚠️ Those reminder(s) already fired or were cancelled.")
            return True
        remaining = [r for r in items if not (r.get("id") in selected_ids and r.get("user_id") == message.author.id)]
        if not _save_reminders(remaining):
            await message.reply("⚠️ Couldn't update reminders file (check `!errors`).")
            return True

    for r in to_cancel:
        task_entry = _reminder_tasks.pop(r["id"], None)
        if task_entry and not task_entry[1].done():
            task_entry[1].cancel()

    if len(to_cancel) == 1:
        r = to_cancel[0]
        await message.reply(f"🗑️ Cancelled reminder: *{trim_reminder_text(r['text'], max_length=50)}*.")
    else:
        await message.reply(f"🗑️ Cancelled **{len(to_cancel)}** reminder(s).")
    return True

async def handle_reminder_command(bot, message, cmd) -> bool:
    if cmd in ("!reminders", "!reminders list", "!reminders status", "!remind list", "!reminder list", "!remind status"):
        async with _REMINDER_LOCK:
            items = [
                r for r in _load_reminders()
                if r.get("user_id") == message.author.id
            ]
        if not items:
            await message.reply("⏰ You have no pending reminders.")
            return True

        items.sort(key=lambda r: r["due_at"])
        lines = []
        for idx, r in enumerate(items, start=1):
            due_dt = datetime.fromtimestamp(r["due_at"], tz=timezone.utc)
            when = format_time_remaining(due_dt)
            short_note = trim_reminder_text(r["text"], max_length=60)
            lines.append(f"**{idx}.** {short_note} (*{when}*)")

        summary = "⏰ **Your Pending Reminders:**\n" + "\n".join(lines)
        if message.guild is not None:
            try:
                for part in split_message(summary):
                    await message.author.send(part)
                await message.reply("📬 Sent your pending reminders via DM.")
            except discord.Forbidden:
                await message.reply("⚠️ I couldn't DM you—check your server privacy settings so I can send your reminder list privately.")
        else:
            for part in split_message(summary):
                await message.reply(part)
        return True

    if cmd in ("!reminders clear", "!remind clear", "!reminder clear"):
        async with _REMINDER_LOCK:
            items = _load_reminders()
            mine = [r for r in items if r.get("user_id") == message.author.id]
            if not mine:
                await message.reply("⏰ You have no pending reminders to clear.")
                return True

            remaining = [r for r in items if r.get("user_id") != message.author.id]
            if not _save_reminders(remaining):
                await message.reply("⚠️ Couldn't update reminders file (check `!errors`).")
                return True

        for r in mine:
            task_entry = _reminder_tasks.pop(r["id"], None)
            if task_entry and not task_entry[1].done():
                task_entry[1].cancel()

        await message.reply(f"🗑️ Cleared **{len(mine)}** pending reminder(s).")
        return True

    if cmd.startswith((
        "!remind cancel", "!remind delete", "!remind remove",
        "!reminder cancel", "!reminder delete", "!reminder remove",
        "!delremind",
    )):
        parts = cmd.split()
        target_arg = parts[-1] if len(parts) >= 2 and not parts[-1].startswith("!") else ""
        async with _REMINDER_LOCK:
            items = [r for r in _load_reminders() if r.get("user_id") == message.author.id]
            items.sort(key=lambda r: r["due_at"])

            if not items:
                await message.reply("⏰ You have no pending reminders to cancel.")
                return True

            if not target_arg or target_arg in ("cancel", "delete", "remove"):
                if message.guild is not None:
                    await message.reply("🔒 To keep your reminders private, run `!remind cancel` in our DMs to pick from your numbered list.")
                    return True
                lines = []
                for idx, r in enumerate(items, start=1):
                    due_dt = datetime.fromtimestamp(r["due_at"], tz=timezone.utc)
                    when = format_time_remaining(due_dt)
                    short_note = trim_reminder_text(r["text"], max_length=60)
                    lines.append(f"**{idx}.** {short_note} (*{when}*)")
                _pending_cancels[message.author.id] = {
                    "expires": time.monotonic() + 60,
                    "ids": [r["id"] for r in items],
                }
                prompt = (
                    "🗑️ **Which reminder do you want to cancel?**\n"
                    + "\n".join(lines)
                    + "\n\nSelect a number, or reply `cancel` to abort."
                )
                for part in split_message(prompt):
                    await message.reply(part)
                return True

            if target_arg.isdigit():
                if message.guild is not None:
                    await message.reply("🔒 To cancel by number safely, run `!remind cancel` in our DMs.")
                    return True
                idx = int(target_arg)
                if idx < 1 or idx > len(items):
                    await message.reply(f"⚠️ Pick a reminder number between `1` and `{len(items)}`.")
                    return True
                target = items[idx - 1]
            else:
                target = next((r for r in items if r.get("id") == target_arg), None)
                if not target:
                    await message.reply(f"⚠️ No pending reminder found with ID `{target_arg}`.")
                    return True

            all_items = _load_reminders()
            remaining = [r for r in all_items if r.get("id") != target["id"]]
            if not _save_reminders(remaining):
                await message.reply("⚠️ Couldn't update reminders file (check `!errors`).")
                return True

        task_entry = _reminder_tasks.pop(target["id"], None)
        if task_entry and not task_entry[1].done():
            task_entry[1].cancel()

        note = "" if message.guild is not None else f": *{trim_reminder_text(target['text'], max_length=50)}*"
        await message.reply(f"🗑️ Cancelled reminder{note}.")
        return True

    if cmd.startswith("!remind"):
        # Remove a private request first, so a typo or a failed save doesn't leave it on show in the server.
        is_private = message.guild is not None and bool(re.match(r"!remind(?:er)?\s+(?:private|dm)\b", cmd))
        deleted_msg = False
        if is_private:
            try:
                await message.delete()
                deleted_msg = True
            except Exception:
                pass
        respond = message.channel.send if deleted_msg else message.reply
        privacy_note = ""
        if is_private:
            privacy_note = (
                "\n🔒 I removed your message to keep it private."
                if deleted_msg
                else "\n🔒 I couldn't delete your message, so it may still be visible to everyone in this channel. Please delete it yourself (or give me **Manage Messages**)."
            )

        match = re.match(
            r"^!\s*remind(?:er)?\s+(?:(?:private|dm)\s+)?(?:me\s+)?(?:in\s+)?(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)\b\s*(?:that\s+|to\s+)?(.+)$",
            message.content.strip(),
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not match:
            await respond(f"⏰ Format: `!remind 30m check laundry` or `!remind private 30m secret note`.{privacy_note}")
            return True

        amount = int(match.group(1))
        unit = match.group(2)[0].lower()
        reminder_text = match.group(3).strip()[:1500]
        multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        delay_seconds = amount * multipliers[unit]

        if delay_seconds <= 0 or delay_seconds > 86400 * 30:
            await respond(f"⏰ Reminder duration must be between `1s` and `30d`.{privacy_note}")
            return True

        reminder = {
            "user_id": message.author.id,
            "due_at": time.time() + delay_seconds,
            "label": f"{amount}{unit}",
            "text": reminder_text,
        }
        async with _REMINDER_LOCK:
            try:
                items = _load_reminders()
                reminder["id"] = _new_reminder_id(items)
                saved = _save_reminders(items + [reminder])
            except RemindersUnavailable:
                saved = False
        if not saved:
            await respond(f"⚠️ Couldn't save that reminder (check `!errors`).{privacy_note}")
            return True

        _schedule_reminder(bot, reminder)
        confirm = f"⏰ Got it — I'll DM you in **`{amount}{unit}`**: *{reminder_text}*"

        if is_private:
            try:
                await message.author.send(confirm)
                notice_text = (
                    "🔒 Private reminder saved — check your DMs."
                    if deleted_msg
                    else "🔒 Reminder saved and sent to your DMs *(I couldn't delete your command message—grant me **Manage Messages** permission to auto-delete it)*."
                )
                notice = await message.channel.send(notice_text)
                if deleted_msg:
                    await notice.delete(delay=6)
            except discord.Forbidden:
                await message.channel.send(f"⚠️ Saved your reminder, but I can't DM you, so it won't reach you unless you allow DMs from this server.{privacy_note}")
        else:
            await message.reply(confirm)
        return True

    return False
