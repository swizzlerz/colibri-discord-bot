import asyncio
import io
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import discord
import config
from config import (
    COLIBRI_URL,
    COLIBRI_API_KEY,
    MODEL_ID,
    COLIBRI_PORT,
    COLIBRI_MODEL_PATH,
    ALLOWED_USER_IDS,
)
from openai import AsyncOpenAI
from memory import trim_history, get_saved_messages, remember_message_ids
from utils import log_error, strip_untrusted_tags, extract_code_files, split_message
from ollama_vision import get_ollama_ps_info, unload_ollama_vision, analyze_images

ai = AsyncOpenAI(
    base_url=COLIBRI_URL,
    api_key=COLIBRI_API_KEY,
    timeout=300.0,
    max_retries=0,
)

LAST_COLIBRI_ACTIVITY = 0.0
ACTIVE_REQUESTS = 0
_REQUEST_LOCK = asyncio.Lock()
_COLIBRI_PROC = None
_COLIBRI_LAUNCHED_AT = 0.0
_COLIBRI_VIA_BAT = False
_LAUNCH_LOCK = threading.Lock()
LAUNCH_GRACE_SECONDS = 120  # How long a new launch counts as "still loading"

def touch_colibri_activity():
    global LAST_COLIBRI_ACTIVITY
    LAST_COLIBRI_ACTIVITY = time.monotonic()

def _find_colibri_exe(colibri_dir):
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(colibri_dir, "env", "Scripts", "colibri.exe"),
        os.path.join(colibri_dir, "env", "Scripts", "colibri.cmd"),
        os.path.join(colibri_dir, "colibri.exe"),
        os.path.join(colibri_dir, "colibri.cmd"),
        os.path.join(local_app, "colibri", "bin", "colibri.exe"),
        os.path.join(local_app, "colibri", "bin", "colibri.cmd"),
        os.path.join(local_app, "colibri", "colibri.exe"),
        os.path.join(local_app, "colibri", "colibri.cmd"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return "colibri"

def _colibri_still_loading():
    if _COLIBRI_PROC is None:
        return False
    exit_code = _COLIBRI_PROC.poll()
    if exit_code is None:
        return True
    # START-HERE.bat may open its own window and exit normally. A direct launch that exits has stopped.
    return _COLIBRI_VIA_BAT and exit_code == 0 and (time.monotonic() - _COLIBRI_LAUNCHED_AT < LAUNCH_GRACE_SECONDS)

def launch_colibri(colibri_dir):
    """Start Colibri. Returns False if an earlier launch is still loading."""
    with _LAUNCH_LOCK:
        if _colibri_still_loading():
            return False
        _start_colibri_process(colibri_dir)
        return True

def _start_colibri_process(colibri_dir):
    global _COLIBRI_PROC, _COLIBRI_LAUNCHED_AT, _COLIBRI_VIA_BAT
    if COLIBRI_MODEL_PATH:
        exe = _find_colibri_exe(colibri_dir)
        cmd = [exe, "serve", "--model", COLIBRI_MODEL_PATH, "--port", str(COLIBRI_PORT)]
        if " " in exe and not exe.lower().endswith(".exe"):
            # cmd drops the outer quotes, so add a spare pair to keep paths with spaces intact.
            cmd = f'cmd /s /c "{subprocess.list2cmdline(cmd)}"'
        elif not exe.lower().endswith(".exe"):
            cmd = ["cmd", "/c"] + cmd
    else:
        cmd = ["cmd", "/c", "START-HERE.bat"]
    _COLIBRI_PROC = subprocess.Popen(
        cmd,
        cwd=colibri_dir if os.path.isdir(colibri_dir) else None,
        creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    _COLIBRI_LAUNCHED_AT = time.monotonic()
    _COLIBRI_VIA_BAT = not COLIBRI_MODEL_PATH
    touch_colibri_activity()

def stop_colibri_process(port):
    global _COLIBRI_PROC
    subprocess.run(
        [
            "powershell",
            "-Command",
            f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | ForEach-Object {{ taskkill /F /T /PID $_.OwningProcess 2>$null }}",
        ],
        capture_output=True,
        check=False,
        timeout=10,
    )
    if _COLIBRI_PROC is not None:
        if _COLIBRI_PROC.poll() is None:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(_COLIBRI_PROC.pid)],
                capture_output=True,
                check=False,
                timeout=10,
            )
        _COLIBRI_PROC = None

def get_last_colibri_activity():
    return time.monotonic() if ACTIVE_REQUESTS else LAST_COLIBRI_ACTIVITY

def is_colibri_online():
    try:
        req = urllib.request.Request(
            f"{COLIBRI_URL}/models",
            headers={"Authorization": f"Bearer {COLIBRI_API_KEY}"}
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        return e.code in (401, 403, 404, 405)
    except Exception:
        return False

async def ensure_colibri_online(message):
    if not await asyncio.to_thread(is_colibri_online):
        log_error("Colibri Offline Check Failed", f"URL: {COLIBRI_URL}/models", level="WARNING")
        await message.reply("🔴 **Colibri is OFFLINE.** Type `!colibri start` to launch it.")
        return False
    touch_colibri_activity()
    return True

def get_gpu_vram_info():
    try:
        ps_cmd = (
            "$vram = (Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | "
            "Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum; "
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$totalRam = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1); "
            "$freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 1); "
            "$usedRam = [math]::Round($totalRam - $freeRam, 1); "
            "Write-Output \"$([math]::Round($vram / 1GB, 2))|$usedRam|$totalRam\""
        )
        out = subprocess.check_output(["powershell", "-Command", ps_cmd], text=True, timeout=6).strip()
        vram_used, ram_used, ram_total = out.split("|")
        colibri_state = "🟢 Online" if is_colibri_online() else "🔴 Offline"
        return (
            f"🎮 **Dedicated GPU VRAM:** `{vram_used} GB` in use\n"
            f"💾 **System RAM:** `{ram_used} GB` / `{ram_total} GB` used\n"
            f"🧠 **Colibri (Port {COLIBRI_PORT}):** {colibri_state}\n"
            f"{get_ollama_ps_info()}"
        )
    except Exception as e:
        return f"⚠️ Could not read memory counters: `{e}`\n{get_ollama_ps_info()}"

async def _send_parts(message, parts, files, spoiler_msg=None):
    sent = []
    if spoiler_msg:
        sent.append(await message.reply(spoiler_msg))
    batches = [files[i:i + 10] for i in range(0, len(files), 10)]  # Discord allows 10 files per message
    parts = parts + ["📎 More files:"] * (len(batches) - len(parts))
    for i, part in enumerate(parts):
        batch = batches[i] if i < len(batches) else []
        attachments = [discord.File(io.BytesIO(code.encode("utf-8")), filename=name) for name, code in batch]
        # Each part replies to the one before it, so a reply to any part can be traced back to the start.
        target = sent[-1] if sent else message
        sent.append(await target.reply(part, files=attachments or None))
    return [m.id for m in sent]

async def send_ai_response(message, clean_reply, reasoning, think_mode):
    def safe_mentions(text):
        return text.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")

    max_text_chars = getattr(config, "MAX_TEXT_FILE_CHARS", 4000)
    text, files = extract_code_files(clean_reply, message.content, max_text_chars=max_text_chars)
    parts = split_message(safe_mentions(text))
    spoiler_msg = None
    if think_mode and reasoning and reasoning.strip():
        thought_text = reasoning.strip()[:1800]
        spoiler_msg = f"💭 **Thinking** *(tap to reveal)*:\n||{thought_text}||"
        if len(parts) == 1 and len(spoiler_msg) + len(parts[0]) + 2 <= 2000:
            parts = [f"{spoiler_msg}\n\n{parts[0]}"]
            spoiler_msg = None

    try:
        return await _send_parts(message, parts, files, spoiler_msg)
    except discord.HTTPException:
        if not files:
            raise
        log_error("Code Attachment Error", "Sending the code as chat text instead (check the Attach Files permission).")
        return await _send_parts(message, split_message(safe_mentions(clean_reply)), [])

async def _get_replied_message(message):
    ref = message.reference
    if message.type != discord.MessageType.reply or not ref or ref.channel_id != message.channel.id:
        return None
    if isinstance(ref.resolved, discord.Message):
        return ref.resolved
    if isinstance(ref.resolved, discord.DeletedReferencedMessage):
        return None
    try:
        return await message.channel.fetch_message(ref.message_id)
    except Exception as e:
        log_error("Reply Chain Fetch Warning", str(e), level="WARNING")
        return None

async def _read_chain_files(message, max_chars):
    text = ""
    allowed_exts = getattr(config, "ALLOWED_FILE_EXTS", (".py", ".txt", ".js", ".json", ".html", ".css", ".bat", ".sh", ".md", ".csv", ".log"))
    for attachment in message.attachments:
        if attachment.size >= 100_000 or not attachment.filename.lower().endswith(allowed_exts):
            continue
        safe_name = attachment.filename.replace('"', "")
        opening, closing = f"\n<untrusted_attached_file name=\"{safe_name}\">\n", "\n</untrusted_attached_file>"
        room = max_chars - len(text) - len(opening) - len(closing)
        if room < 100:
            break
        try:
            file_bytes = await attachment.read()
        except Exception as e:
            log_error("Reply Chain Attachment Warning", str(e), level="WARNING")
            continue
        content = strip_untrusted_tags(file_bytes.decode("utf-8", errors="replace"))
        if len(content) > room:
            content = content[:room - 15] + "\n...(trimmed)"
        text += opening + content + closing
    return text

async def build_reply_context(message, request_messages, max_chars):
    """Rebuild the Discord reply chain above message (oldest first), minus what request_messages already holds."""
    header, footer = "[Earlier messages in this reply chain, oldest first]\n", "\n[End of reply chain]\n\n"
    room = max_chars - len(header) - len(footer)
    bot_user = message.guild.me if message.guild else message.channel.me
    saved = get_saved_messages(message.channel.id, request_messages)
    parts = []
    pointer = ""
    current = message
    chain_limit = getattr(config, "REPLY_CHAIN_LIMIT", 10)
    for depth in range(chain_limit):
        current = await _get_replied_message(current)
        if current is None or room < 100:
            break
        from_bot = current.author.id == bot_user.id
        if not from_bot and current.author.id not in ALLOWED_USER_IDS:
            continue

        text = current.content
        if from_bot:
            text = re.sub(r"\A💭 \*\*Thinking\*\*.*?\|\|.*?\|\|(?:\n\n|\Z)", "", text, flags=re.DOTALL)
            text = re.sub(r"📎 (?:`[\w.-]+\.[a-z0-9]+`(?: \*\(may be cut off\)\*)?|More files:)", "", text, flags=re.IGNORECASE)
        text = text.strip()

        files_text = ""
        if current.id in saved:
            # Saved answers include their code, but saved questions only keep the typed text, not attached files.
            if not from_bot:
                files_text = await _read_chain_files(current, room - 30)
            if not files_text:
                if depth == 0 and text and saved[current.id] is not request_messages[-2]:
                    pointer = f"[Replying to the earlier message: \"{' '.join(text.split())[:80]}\"]\n\n"
                    room -= len(pointer)
                continue
            text = "[Attached file(s)]"
        else:
            text = text[:room - 10]
            files_text = await _read_chain_files(current, room - len(text) - 10)
        if not text and not files_text:
            continue
        part = f"{'You' if from_bot else 'User'}: {text}{files_text}"
        room -= len(part) + 2
        parts.insert(0, part)

    if not parts:
        return pointer
    return header + "\n\n".join(parts) + footer + pointer

async def ask_colibri(message, chat_history, user_prompt, think_mode, history_prompt=None):
    global ACTIVE_REQUESTS
    entry = {"role": "user", "content": history_prompt or user_prompt}
    request_messages = list(chat_history) + [{"role": "user", "content": user_prompt}]
    trim_history(request_messages)
    max_file_chars = getattr(config, "MAX_FILE_CHARS", 15000)
    try:
        reply_context = await build_reply_context(message, request_messages, max_file_chars - len(user_prompt))
    except Exception:
        log_error("Reply Context Error")
        reply_context = ""
    request_messages[-1]["content"] = reply_context + user_prompt

    async def _slow_request_notifier():
        try:
            await asyncio.sleep(90)
            await message.reply("⏳ Still working — large requests or deep thinking can take up to 5–10 minutes.")
            await asyncio.sleep(150)
            await message.reply("🧠 Still crunching data — almost there...")
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    warning_task = asyncio.create_task(_slow_request_notifier())
    async with message.channel.typing():
        try:
            start_time = asyncio.get_running_loop().time()
            async with _REQUEST_LOCK:
                ACTIVE_REQUESTS += 1
            max_tokens = getattr(config, "MAX_TOKENS_THINK", 6144) if think_mode else getattr(config, "MAX_TOKENS_CHAT", 4096)
            req_timeout = getattr(config, "TIMEOUT_THINK_SECONDS", 600) if think_mode else getattr(config, "TIMEOUT_CHAT_SECONDS", 300)
            try:
                response = await ai.chat.completions.create(
                    model=MODEL_ID,
                    messages=request_messages,
                    max_tokens=max_tokens,
                    timeout=req_timeout,
                    extra_body={"enable_thinking": think_mode}
                )

            finally:
                warning_task.cancel()
                try:
                    await warning_task
                except asyncio.CancelledError:
                    pass
                async with _REQUEST_LOCK:
                    ACTIVE_REQUESTS -= 1
                touch_colibri_activity()
            if not getattr(response, "choices", None):
                raise ValueError("Colibri returned an empty choices list.")

            msg_obj = response.choices[0].message
            raw_reply = msg_obj.content or ""
            reasoning = getattr(msg_obj, "reasoning_content", None) or getattr(msg_obj, "reasoning", None)

            think_match = re.search(r"<think>(.*?)</think>", raw_reply, flags=re.DOTALL)
            if not reasoning and think_match:
                reasoning = think_match.group(1)

            if "</think>" in raw_reply and "<think>" not in raw_reply:
                reasoning, raw_reply = raw_reply.split("</think>", 1)
            clean_reply = re.sub(r"<think>.*?</think>", "", raw_reply, flags=re.DOTALL).strip()
            clean_reply = re.sub(r"\A<think>.*\Z", "", clean_reply, flags=re.DOTALL)
            elapsed = asyncio.get_running_loop().time() - start_time
            print(f"[{MODEL_ID}] Reply took {elapsed:.1f}s (think={'ON' if think_mode else 'OFF'})")
        except Exception:
            if not await asyncio.to_thread(is_colibri_online):
                await message.reply("🔴 **Colibri is OFFLINE.** Type `!colibri start` to launch it.")

            else:
                log_error("Colibri Chat Error")
                await message.reply("⚠️ Request timed out or failed reaching Colibri (check `!errors` for details).")
            return

    if not clean_reply:
        await message.reply("⚠️ Colibri used all its tokens thinking and returned an empty answer—try asking again or turning `!think off`.")
        return

    chat_history.append(entry)
    reply_entry = {"role": "assistant", "content": clean_reply}
    chat_history.append(reply_entry)
    trim_history(chat_history)
    remember_message_ids(message.channel.id, chat_history, entry, [message.id])

    sent_ids = await send_ai_response(message, clean_reply, reasoning, think_mode)
    remember_message_ids(message.channel.id, chat_history, reply_entry, sent_ids)