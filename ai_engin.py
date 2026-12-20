import asyncio
import io
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
import discord
from openai import AsyncOpenAI
from config import (
    COLIBRI_URL,
    COLIBRI_API_KEY,
    MODEL_ID,
    OLLAMA_URL,
    VISION_MODEL,
    COLIBRI_PORT,
)
from memory import trim_history
from utils import log_error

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

def touch_colibri_activity():
    global LAST_COLIBRI_ACTIVITY
    LAST_COLIBRI_ACTIVITY = time.monotonic()

def launch_colibri(colibri_dir):
    global _COLIBRI_PROC
    _COLIBRI_PROC = subprocess.Popen(
        ["cmd", "/c", "START-HERE.bat"],
        cwd=colibri_dir,
        creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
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
        await message.reply("🔴 **Colibri is OFFLINE.** Type `!start` to launch it.")
        return False
    touch_colibri_activity()
    return True

def get_ollama_ps_info():
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/ps", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = data.get("models", [])
            if not models:
                return "🟢 **Ollama:** Idle (no models loaded in VRAM)."
            lines = ["🖼️ **Ollama Active Models:**"]
            for m in models:
                name = m.get("name", "unknown")
                vram_gb = round(m.get("size_vram", 0) / (1024**3), 2)
                total_gb = round(m.get("size", 0) / (1024**3), 2)
                expires = m.get("expires_at", "")[:19].replace("T", " ")
                lines.append(f"• `{name}` — **{vram_gb} GB** VRAM / {total_gb} GB total (unloads around `{expires}`)")
            return "\n".join(lines)
    except Exception:
        return "🔴 **Ollama:** Offline or unreachable."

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

def unload_ollama_vision():
    payload = json.dumps({
        "model": VISION_MODEL,
        "keep_alive": 0
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=10):
        pass

async def analyze_images(b64_images, prompt_text):
    payload = json.dumps({
        "model": VISION_MODEL,
        "messages": [{
            "role": "user",
            "content": prompt_text or "Describe this image clearly and concisely.",
            "images": b64_images
        }],
        "stream": False,
        "keep_alive": "5m"
    }).encode("utf-8")

    def call_ollama_vision():
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read().decode("utf-8"))

    start_time = asyncio.get_running_loop().time()
    result = await asyncio.wait_for(asyncio.to_thread(call_ollama_vision), timeout=190)
    elapsed = asyncio.get_running_loop().time() - start_time
    print(f"[{VISION_MODEL}] Vision took {elapsed:.1f}s")
    try:
        return result["message"]["content"].strip()
    except (KeyError, TypeError) as e:
        raise ValueError(f"Unexpected Ollama vision response: {result}") from e

async def send_ai_response(message, clean_reply, reasoning, think_mode):
    clean_reply = clean_reply.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")
    if think_mode and reasoning and reasoning.strip():
        thought_text = reasoning.strip()[:1800]
        spoiler_msg = f"💭 **Thinking** *(tap to reveal)*:\n||{thought_text}||"
        
        if len(spoiler_msg) + len(clean_reply) + 2 <= 2000:
            await message.reply(f"{spoiler_msg}\n\n{clean_reply}")
        elif len(clean_reply) <= 2000:
            await message.reply(spoiler_msg)
            await message.channel.send(clean_reply)
        else:
            await message.reply(spoiler_msg)
            file_data = io.BytesIO(clean_reply.encode("utf-8"))
            await message.channel.send(
                "📄 Answer was over 2,000 characters, so I attached it as a file:",
                file=discord.File(file_data, filename="reply.txt")
            )
    else:
        if len(clean_reply) <= 2000:
            await message.reply(clean_reply)
        else:
            file_data = io.BytesIO(clean_reply.encode("utf-8"))
            await message.reply(
                "📄 Reply was over 2,000 characters, so I attached it as a file:",
                file=discord.File(file_data, filename="reply.txt")
            )

async def ask_colibri(message, chat_history, user_prompt, think_mode, history_prompt=None):
    global ACTIVE_REQUESTS
    entry = {"role": "user", "content": history_prompt or user_prompt}
    request_messages = list(chat_history) + [{"role": "user", "content": user_prompt}]
    trim_history(request_messages)

    async def _slow_request_notifier():
        try:
            await asyncio.sleep(90)
            await message.reply("⏳ Still working — large requests or deep thinking can take up to 3–5 minutes.")
            await asyncio.sleep(90)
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
            try:
                response = await ai.chat.completions.create(
                    model=MODEL_ID,
                    messages=request_messages,
                    max_tokens=4096 if think_mode else 2048,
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

            clean_reply = re.sub(r"<think>.*?</think>", "", raw_reply, flags=re.DOTALL).strip()
            clean_reply = re.sub(r"\A<think>.*\Z", "", clean_reply, flags=re.DOTALL)
            elapsed = asyncio.get_running_loop().time() - start_time
            print(f"[{MODEL_ID}] Reply took {elapsed:.1f}s (think={'ON' if think_mode else 'OFF'})")
        except Exception:
            if not await asyncio.to_thread(is_colibri_online):
                await message.reply("🔴 **Colibri is OFFLINE.** Type `!start` to launch it.")
            else:
                log_error("Colibri Chat Error")
                await message.reply("⚠️ Request timed out or failed reaching Colibri (check `!errors` for details).")
            return

    if not clean_reply:
        await message.reply("⚠️ Colibri used all its tokens thinking and returned an empty answer—try asking again or turning `!think off`.")
        return

    chat_history.append(entry)
    chat_history.append({"role": "assistant", "content": clean_reply})
    trim_history(chat_history)

    await send_ai_response(message, clean_reply, reasoning, think_mode)