import os
import re
import sys
import asyncio
import base64
import discord
from utils import log_error, strip_untrusted_tags
import time
import config
from config import (
    DISCORD_TOKEN,
    ALLOWED_USER_IDS,
    COLIBRI_DIR,
    AUTO_START_COLIBRI,
    IDLE_UNLOAD_MINUTES,
    MAX_FILE_CHARS,
    COLIBRI_HOST,
    COLIBRI_PORT,
    VISION_MODEL,
    BOT_VERSION,
)
from memory import (
    get_chat_history, 
    get_channel_settings, 
    get_channel_lock,
    trim_history,
    remember_message_ids,
    bump_stat,
)
from web_tools import(
    needs_web_search, 
    run_web_search,
    get_live_weather,
)
from commands import(
    handle_command,
    restore_pending_reminders,
)
from ai_engin import (
    is_colibri_online,
    ensure_colibri_online,
    touch_colibri_activity,
    get_last_colibri_activity,
    launch_colibri,
    stop_colibri_process,
    analyze_images,
    ask_colibri,
    send_ai_response,
)
from reminders import handle_pending_reminder_cancel

intents = discord.Intents.default()
intents.message_content = True
STARTUP = {"autostart_done": False}

def ignore_win_socket_reset(loop, context):
    exc = context.get("exception")
    if isinstance(exc, ConnectionResetError):
        return
    loop.default_exception_handler(context)

def create_bot():
    bot = discord.Client(
        intents=intents,
        allowed_mentions=discord.AllowedMentions.none(),
    )

    @bot.event
    async def setup_hook():
        asyncio.get_running_loop().set_exception_handler(ignore_win_socket_reset)

    async def idle_vram_watcher():
        if IDLE_UNLOAD_MINUTES <= 0 or COLIBRI_HOST not in ("127.0.0.1", "localhost", "::1"):
            return
        idle_limit = IDLE_UNLOAD_MINUTES * 60
        was_online = True
        while not bot.is_closed():
            await asyncio.sleep(60)
            online = await asyncio.to_thread(is_colibri_online)
            if online and not was_online:
                touch_colibri_activity()
            was_online = online
            last_used = get_last_colibri_activity()
            if last_used <= 0:
                continue
            if (time.monotonic() - last_used) >= idle_limit and await asyncio.to_thread(is_colibri_online):
                try:
                    await asyncio.to_thread(stop_colibri_process, COLIBRI_PORT)
                    was_online = False
                    print(f"[Idle Watcher] Auto-stopped Colibri after {IDLE_UNLOAD_MINUTES}m of inactivity to free VRAM.")
                except Exception as e:
                    log_error("Idle Auto-Unload Error", str(e))

    @bot.event
    async def on_ready():
        print(f"Online as {bot.user} | Colibri Discord Companion v{BOT_VERSION}")
        print("Ready for commands (!help, !ping, !version, !readme, !colibri, !ollama, !search, !web, !clear, !deletechat, !memory, !stats, !ps, !vram, !remind, !reminders, !think, !open, !errors, !logs)")
        restore_pending_reminders(bot)
        if await asyncio.to_thread(is_colibri_online):
            touch_colibri_activity()
        if not getattr(bot, "_idle_watcher_started", False):
            bot._idle_watcher_started = True
            asyncio.create_task(idle_vram_watcher())

        first_ready = not STARTUP["autostart_done"]
        STARTUP["autostart_done"] = True
        if first_ready and AUTO_START_COLIBRI and not await asyncio.to_thread(is_colibri_online):
            try:
                launch_colibri(COLIBRI_DIR)
                print("Auto-starting Colibri in background...")

                async def log_when_ready():
                    for _ in range(25):  # Checks every 3s for up to 75 seconds
                        await asyncio.sleep(3)
                        if await asyncio.to_thread(is_colibri_online):
                            touch_colibri_activity()
                            print("Colibri engine is loaded and ready!")
                            return

                asyncio.create_task(log_when_ready())
            except Exception as e:
                log_error("Auto-Start Error", str(e))
                print(f"Auto-start Colibri failed: {e}")

    @bot.event
    async def on_message(message):
        if message.author == bot.user or message.author.id not in ALLOWED_USER_IDS:
            return
        att_info = f" files={[a.filename for a in message.attachments]}" if message.attachments else ""
        msg_type = getattr(message.type, "name", message.type)
        is_private = re.match(r"!\s*remind\s+(?:private|dm)\b", message.content.strip(), flags=re.IGNORECASE)
        shown = "[private reminder]" if is_private else message.content[:40]
        print(f"[MSG] ch={message.channel.id} type={msg_type} ref={bool(message.reference)}{att_info} text={shown!r}")

        bump_stat("messages")
        cmd = re.sub(r"^!\s+", "!", message.content.strip().lower())
        chat_history = get_chat_history(message.channel.id)
        settings = get_channel_settings(message.channel.id)

        if not cmd.startswith("!") and await handle_pending_reminder_cancel(message):
            return

        if cmd.startswith("!") and await handle_command(bot, message, cmd, chat_history, settings):
            return

        # Collect direct + forwarded message content and attachments
        snapshots = getattr(message, "message_snapshots", None) or []
        all_attachments = list(message.attachments)
        forwarded_parts = []
        for snap in snapshots:
            snap_text = (getattr(snap, "content", None) or "").strip()
            if snap_text:
                forwarded_parts.append(snap_text)
            all_attachments.extend(getattr(snap, "attachments", None) or [])

        effective_content = message.content
        if forwarded_parts:
            fwd_block = "[Forwarded message]\n" + "\n\n".join(forwarded_parts)
            effective_content = f"{effective_content}\n\n{fwd_block}".strip() if effective_content.strip() else fwd_block

        # Image Attachments -> Ollama (unloads after 5m)
        image_attachments = [
            a for a in all_attachments
            if (a.content_type and a.content_type.startswith("image/"))
            or a.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))
        ]

        if image_attachments:
            if any(img.size > 10_000_000 for img in image_attachments[:2]):
                await message.reply("⚠️ Image is too large (10 MB max per image).")
                return
            async with message.channel.typing():
                try:
                    b64_images = []
                    for img in image_attachments[:2]:
                        img_bytes = await img.read()
                        b64_images.append(base64.b64encode(img_bytes).decode("utf-8"))

                    bump_stat("vision_calls")
                    reply = await analyze_images(b64_images, effective_content.strip())

                    async with get_channel_lock(message.channel.id):
                        entry = {"role": "user", "content": f"[User uploaded an image: {effective_content.strip() or 'No caption'}]"}
                        reply_entry = {"role": "assistant", "content": reply}
                        chat_history.extend([entry, reply_entry])
                        trim_history(chat_history)
                        remember_message_ids(message.channel.id, chat_history, entry, [message.id])

                    sent_ids = await send_ai_response(message, f"🖼️ *(via `{VISION_MODEL}`, unloads in 5m)*\n{reply}", None, False)
                    remember_message_ids(message.channel.id, chat_history, reply_entry, sent_ids)
                except Exception:
                    log_error("Vision Error")
                    await message.reply("⚠️ Vision error (check `!errors` or ensure Ollama is running).")
            return

        # Normal AI Chat (image attachments + text chat stays right here!)
        allowed_exts = getattr(config, "ALLOWED_FILE_EXTS", (".py", ".txt", ".js", ".json", ".html", ".css", ".bat", ".sh", ".md", ".csv", ".log"))
        user_text = effective_content
        for attachment in all_attachments:
            if attachment.size < 100_000 and attachment.filename.lower().endswith(allowed_exts):
                try:
                    file_bytes = await attachment.read()
                except Exception:
                    log_error("Attachment Download Error")
                    await message.reply("⚠️ Couldn't download that attachment — please try again.")
                    return
                file_content = file_bytes.decode("utf-8", errors="replace")
                safe_file_content = strip_untrusted_tags(file_content)
                safe_name = attachment.filename.replace('"', "")
                user_text += f"\n\n<untrusted_attached_file name=\"{safe_name}\">\n{safe_file_content}\n</untrusted_attached_file>"

        skipped = [a.filename for a in all_attachments if "name=\"" + a.filename.replace("\"", "") + "\"" not in user_text]
        if skipped:
            await message.reply("⚠️ I could not read: " + ", ".join(skipped)[:300] + " (unsupported type or over 100 KB).")
        if not user_text.strip():
            return

        if len(user_text) > MAX_FILE_CHARS:
            await message.reply(
                f"⚠️ Combined message + attached files is too large (`{len(user_text):,}` chars — `{MAX_FILE_CHARS:,}` max) "
                "and may time out on local VRAM. Adjust `MAX_FILE_CHARS` in `discord_token.env` or upload fewer files!"
            )
            return

        if not await ensure_colibri_online(message):
            return

        typed = effective_content.strip().lower()
        weather_intent = bool(
            len(typed) <= 120
            and re.search(r"\b(weather|forecast|forcast)s?\b|\btemperatures?\b.*\b(outside|today|tonight|tomorrow|in [^\W\d_])", typed)
            and ("?" in typed or re.search(r"\b(what|whats|how|will it|is it|check|tell me|give me)\b", typed))
        )

        if weather_intent:
            bump_stat("weather_calls")
            async with message.channel.typing():
                weather_context = await asyncio.to_thread(get_live_weather, effective_content)
            if weather_context:
                user_text += weather_context
            else:
                await message.reply("⚠️ Could not fetch live weather right now (check `!errors`).")
                return
        elif typed and needs_web_search(typed, settings["web"]):
            bump_stat("web_searches")
            search_q = effective_content.strip()
            if len(search_q.split()) <= 5:
                prev_user = next(
                    (m["content"] for m in reversed(chat_history) if m.get("role") == "user" and not m["content"].startswith("[")),
                    ""
                )
                if prev_user:
                    search_q = f"{prev_user[:80]} {search_q}"
            async with message.channel.typing():
                search_context = await asyncio.to_thread(run_web_search, search_q[:200])
            if search_context:
                user_text += search_context
            else:
                await message.reply("⚠️ Live web search returned 0 results (check `!errors` or try simpler keywords)—skipping AI reply so it doesn't guess.")
                return

        clean_history_text = effective_content.strip() or "[Attached file(s)]"
        bump_stat("ai_calls")
        async with get_channel_lock(message.channel.id):
            await ask_colibri(
                message,
                chat_history,
                user_text,
                settings["think"],
                history_prompt=clean_history_text,
            )

    return bot

async def run_forever():
    while True:
        client = create_bot()
        try:
            await client.start(DISCORD_TOKEN)
        except (KeyboardInterrupt, SystemExit):
            await client.close()
            print("Bot manually stopped.")
            break
        except discord.errors.LoginFailure:
            print("❌ Invalid Discord token! Check DISCORD_TOKEN in discord_token.env and restart.")
            break
        except discord.errors.PrivilegedIntentsRequired:
            print("❌ Enable Message Content Intent in the Discord Developer Portal, then restart.")
            break
        except Exception as e:
            log_error("Crash")
            print(f"Network/Bot error ({e}). Reconnecting in 15 seconds...")
            try:
                await asyncio.wait_for(client.close(), timeout=5)
            except Exception:
                pass
            await asyncio.sleep(15)

_INSTANCE_LOCK_FH = None

def acquire_instance_lock(lock_path=None):
    """Prevent two copies of bot.py from running in the same directory at the same time."""
    global _INSTANCE_LOCK_FH
    if lock_path is None:
        lock_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot.lock")
    fh = open(lock_path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    fh.seek(0)
    fh.truncate()
    fh.write(f"{os.getpid()}\n")
    fh.flush()
    _INSTANCE_LOCK_FH = fh
    return True

if __name__ == "__main__":
    if not acquire_instance_lock():
        print("⚠️ Another instance of bot.py is already running in this folder — exiting.")
        sys.exit(1)
    try:
        asyncio.run(run_forever())
    except KeyboardInterrupt:
        print("Bot manually stopped.")

