import asyncio
import os
import time
import discord
from utils import log_error
from config import (
    COLIBRI_DIR,
    COLIBRI_MODEL_PATH,
    ERROR_LOG_PATH,
    VISION_MODEL,
    BOT_VERSION,
    BOT_BUILD,
    IDLE_UNLOAD_MINUTES,
    COLIBRI_PORT,
    COLIBRI_HOST,
)
from memory import load_stats, STARTED_AT
from ai_engin import (
    is_colibri_online,
    launch_colibri,
    stop_colibri_process,
    get_gpu_vram_info,
)
from ollama_vision import (
    get_ollama_ps_info,
    unload_ollama_vision,
    is_ollama_online,
    launch_ollama,
    stop_ollama_process,
)

_COLIBRI_LOCK = asyncio.Lock()
_colibri_notify_task = None
_OLLAMA_LOCK = asyncio.Lock()
_ollama_notify_task = None

async def handle_system_command(message, cmd):
    if cmd.startswith(("!errors", "!logs")):
        if not os.path.exists(ERROR_LOG_PATH) or os.path.getsize(ERROR_LOG_PATH) == 0:
            await message.reply("✅ `error.log` is empty — no errors logged!")
            return True

        if "clear" in cmd:
            with open(ERROR_LOG_PATH, "w", encoding="utf-8") as f:
                f.write("")
            await message.reply("🧹 `error.log` has been cleared.")
            return True

        if "file" in cmd:
            await message.reply(
                "📄 Here is the full `error.log` file:",
                file=discord.File(ERROR_LOG_PATH, filename="error.log"),
            )
            return True

        with open(ERROR_LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            content = f.read().strip()

        recent = content[-1850:]
        prefix = "...(older logs trimmed)\n" if len(content) > 1850 else ""
        await message.reply(f"📋 **Recent Error Logs:**\n```text\n{prefix}{recent}\n```")
        return True

    if cmd == "!stats":
        stats = load_stats()
        uptime_sec = int(time.monotonic() - STARTED_AT)
        days, rem = divmod(uptime_sec, 86400)
        hours, rem = divmod(rem, 3600)
        mins, _ = divmod(rem, 60)
        uptime_str = f"{days}d {hours}h {mins}m" if days else f"{hours}h {mins}m"
        idle_str = f"{IDLE_UNLOAD_MINUTES}m" if IDLE_UNLOAD_MINUTES > 0 else "Disabled"
        await message.reply(
            f"📊 **Bot Stats** (`v{BOT_VERSION}`, build `{BOT_BUILD}`)\n"
            f"• **Session uptime:** `{uptime_str}`\n"
            f"• **Messages seen:** `{stats['messages']}`\n"
            f"• **Colibri AI calls:** `{stats['ai_calls']}`\n"
            f"• **Vision calls:** `{stats['vision_calls']}`\n"
            f"• **Web searches:** `{stats['web_searches']}`\n"
            f"• **Weather lookups:** `{stats['weather_calls']}`\n"
            f"• **Idle VRAM unload:** `{idle_str}`"
        )
        return True

    if cmd.startswith("!colibri"):
        global _colibri_notify_task
        arg = cmd.removeprefix("!colibri").strip()

        if arg == "start":
            async with _COLIBRI_LOCK:
                if await asyncio.to_thread(is_colibri_online):
                    await message.reply("🟢 Colibri is already online!")
                    return True
                bat_path = os.path.join(COLIBRI_DIR, "START-HERE.bat")
                if COLIBRI_MODEL_PATH and not os.path.isdir(COLIBRI_MODEL_PATH):
                    await message.reply("⚠️ Could not find the model folder — check `COLIBRI_MODEL_PATH` in `discord_token.env`.")
                    return True
                if not COLIBRI_MODEL_PATH and not os.path.exists(bat_path):
                    await message.reply(f"⚠️ Could not find `START-HERE.bat` in `{COLIBRI_DIR}` — check `COLIBRI_DIR` in `discord_token.env`.")
                    return True
                try:
                    if await asyncio.to_thread(launch_colibri, COLIBRI_DIR) is False:
                        await message.reply("⏳ Colibri is already starting — I'll let you know as soon as it's ready!")
                    else:
                        await message.reply("🚀 Launching Colibri on your PC... I'll let you know as soon as it's ready!")

                    if _colibri_notify_task and not _colibri_notify_task.done():
                        _colibri_notify_task.cancel()

                    async def notify_start_ready():
                        try:
                            for _ in range(25):  # Checks every 3s for up to 75 seconds
                                await asyncio.sleep(3)
                                if await asyncio.to_thread(is_colibri_online):
                                    await message.channel.send("🟢 **Colibri is loaded and ready!**")
                                    return
                            await message.channel.send("⚠️ Colibri is taking longer than expected to boot — check `!colibri` or the PC window.")
                        except asyncio.CancelledError:
                            pass

                    _colibri_notify_task = asyncio.create_task(notify_start_ready())
                except Exception:
                    log_error("Colibri Start Error")
                    await message.reply("⚠️ Failed to start Colibri (check `!errors` and `COLIBRI_DIR` in `discord_token.env`).")
            return True

        if arg == "stop":
            async with _COLIBRI_LOCK:
                if _colibri_notify_task and not _colibri_notify_task.done():
                    _colibri_notify_task.cancel()
                    _colibri_notify_task = None

                if not await asyncio.to_thread(is_colibri_online):
                    await message.reply("🔴 Colibri is already offline.")
                    return True

                if COLIBRI_HOST not in ("127.0.0.1", "localhost", "::1"):
                    await message.reply(f"⚠️ `!colibri stop` only works when Colibri is running locally (`{COLIBRI_HOST}` is a remote host).")
                    return True

                try:
                    await asyncio.to_thread(stop_colibri_process, COLIBRI_PORT)
                    await asyncio.sleep(1)
                    if not await asyncio.to_thread(is_colibri_online):
                        await message.reply("🛑 **Colibri stopped.** Memory freed — type `!colibri start` anytime to wake it back up.")
                    else:
                        await message.reply(f"⚠️ Stop command ran, but port `{COLIBRI_PORT}` is still responding — check the Colibri window.")
                except Exception:
                    log_error("Colibri Stop Error")
                    await message.reply("⚠️ Failed to stop Colibri (check `!errors` for details).")
            return True

        if await asyncio.to_thread(is_colibri_online):
            await message.reply(f"🟢 **Colibri is ONLINE** and listening on port `{COLIBRI_PORT}`.")
        else:
            await message.reply(f"🔴 **Colibri is OFFLINE** (port `{COLIBRI_PORT}`). Type `!colibri start` to launch it.")
        return True
    
    if cmd.startswith("!ollama"):
        global _ollama_notify_task
        arg = cmd.removeprefix("!ollama").strip()

        if arg == "unload":
            async with _OLLAMA_LOCK:
                try:
                    await asyncio.to_thread(unload_ollama_vision)
                    await message.reply(f"🖼️ Unloaded **`{VISION_MODEL}`** from VRAM immediately.")
                except Exception:
                    log_error("Vision Unload Error")
                    await message.reply("⚠️ Couldn't confirm vision unload (check `!ps` and `!errors`).")
            return True

        if arg == "start":
            async with _OLLAMA_LOCK:
                if await asyncio.to_thread(is_ollama_online):
                    await message.reply("🟢 Ollama is already online!")
                    return True
                try:
                    await asyncio.to_thread(launch_ollama)
                    await message.reply("🚀 Starting Ollama in the background... I'll let you know as soon as it's ready!")

                    if _ollama_notify_task and not _ollama_notify_task.done():
                        _ollama_notify_task.cancel()

                    async def notify_ollama_ready():
                        try:
                            for _ in range(15):  # Checks every 2s for up to 30s
                                await asyncio.sleep(2)
                                if await asyncio.to_thread(is_ollama_online):
                                    await message.channel.send("🟢 **Ollama is online and ready for vision!**")
                                    return
                            await message.channel.send("⚠️ Ollama is taking longer than expected to respond — check `!ollama` or ensure Ollama is installed.")
                        except asyncio.CancelledError:
                            pass

                    _ollama_notify_task = asyncio.create_task(notify_ollama_ready())
                except ValueError as e:
                    await message.reply(f"⚠️ {e}")
                except Exception:
                    log_error("Ollama Start Error")
                    await message.reply("⚠️ Failed to start Ollama (ensure `ollama` is installed and in PATH, or check `!errors`).")
            return True

        if arg == "stop":
            async with _OLLAMA_LOCK:
                if _ollama_notify_task and not _ollama_notify_task.done():
                    _ollama_notify_task.cancel()
                    _ollama_notify_task = None

                if not await asyncio.to_thread(is_ollama_online):
                    await message.reply("🔴 Ollama is already offline.")
                    return True
                try:
                    await asyncio.to_thread(stop_ollama_process)
                    await asyncio.sleep(1)
                    if not await asyncio.to_thread(is_ollama_online):
                        await message.reply("🛑 **Ollama stopped.** RAM/VRAM freed — type `!ollama start` anytime to wake it back up.")
                    else:
                        await message.reply("⚠️ Stop command ran, but Ollama is still responding.")
                except (ValueError, RuntimeError) as e:
                    await message.reply(f"⚠️ {e}")
                except Exception:
                    log_error("Ollama Stop Error")
                    await message.reply("⚠️ Failed to stop Ollama (check `!errors` for details).")
            return True

        if await asyncio.to_thread(is_ollama_online):
            ps_info = await asyncio.to_thread(get_ollama_ps_info)
            await message.reply(f"🟢 **Ollama is ONLINE**\n{ps_info}")
        else:
            await message.reply("🔴 **Ollama is OFFLINE.** Type `!ollama start` to launch it.")
        return True

    if cmd == "!ps":
        info = await asyncio.to_thread(get_ollama_ps_info)
        await message.reply(info)
        return True

    if cmd == "!vram":
        async with message.channel.typing():
            info = await asyncio.to_thread(get_gpu_vram_info)
            await message.reply(info)
        return True

    return False
