import asyncio
import json
import subprocess
import urllib.parse
import urllib.request
from config import OLLAMA_URL, VISION_MODEL

_OLLAMA_PROC = None

def _require_local_ollama():
    parsed = urllib.parse.urlparse(OLLAMA_URL)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(f"Refusing to manage remote Ollama host: {host}")

def is_ollama_online():
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False

def launch_ollama():
    global _OLLAMA_PROC
    _require_local_ollama()
    if _OLLAMA_PROC is not None and _OLLAMA_PROC.poll() is None:
        return
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    _OLLAMA_PROC = subprocess.Popen(
        ["ollama", "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )

def stop_ollama_process():
    global _OLLAMA_PROC
    _require_local_ollama()
    if _OLLAMA_PROC is None or _OLLAMA_PROC.poll() is not None:
        _OLLAMA_PROC = None
        raise RuntimeError("Ollama was not started by this bot (close it manually on the PC or use !ollama unload to free VRAM).")


    pid = _OLLAMA_PROC.pid
    subprocess.run(
        ["taskkill", "/F", "/T", "/PID", str(pid)],
        capture_output=True,
        check=True,
        timeout=10,
    )
    _OLLAMA_PROC = None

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
