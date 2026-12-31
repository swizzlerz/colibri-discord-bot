import json
import os
import tempfile
import time
from typing import Any

DEFAULT_PREFS_PATH = "channel_prefs.json"


class PrefsUnavailable(Exception):
    """The preferences file exists but can't be read right now, so it must not be replaced."""


def load_channel_prefs(filepath: str = DEFAULT_PREFS_PATH) -> dict[int, dict[str, Any]]:
    """
    Load per-channel preferences from JSON, converting string channel IDs
    back to integer keys. Returns an empty dict if the file doesn't exist
    or is corrupted (a corrupted file is kept as <name>.bad.tmp). Raises
    PrefsUnavailable if the file can't be read or kept.
    """
    try:
        # Bytes let json work out the encoding (UTF-8 or UTF-16).
        with open(filepath, "rb") as f:
            raw_data = json.loads(f.read())
        if not isinstance(raw_data, dict):
            raise ValueError("channel preferences are not a JSON object")
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise PrefsUnavailable(str(e)) from e
    except ValueError:
        try:
            os.replace(filepath, f"{filepath}.bad.{int(time.time() * 1000)}.tmp")
        except OSError as e:
            raise PrefsUnavailable(str(e)) from e
        return {}

    prefs: dict[int, dict[str, Any]] = {}
    for ch_id_str, settings in raw_data.items():
        if not isinstance(settings, dict):
            continue
        try:
            ch_id = int(ch_id_str)
        except ValueError:
            continue

        # Keep only expected keys with valid fallback defaults
        prefs[ch_id] = {
            "think": bool(settings.get("think", False)),
            "web": settings.get("web", "auto") if settings.get("web") in ("auto", "on", "off") else "auto",
        }

    return prefs


def save_channel_prefs(
    prefs: dict[int, dict[str, Any]],
    filepath: str = DEFAULT_PREFS_PATH,
) -> bool:
    """
    Atomically save per-channel preferences to JSON by writing to a temp
    file in the same directory and calling os.replace().
    """
    directory = os.path.dirname(os.path.abspath(filepath))
    os.makedirs(directory, exist_ok=True)

    # Convert integer keys to strings explicitly for clean JSON serialization
    serializable = {str(ch_id): settings for ch_id, settings in prefs.items()}

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=directory,
            prefix=".channel_prefs_",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            json.dump(serializable, tmp_file, indent=2)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())

        os.replace(tmp_path, filepath)
        return True
    except OSError:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def update_channel_pref(
    prefs: dict[int, dict[str, Any]],
    channel_id: int,
    key: str,
    value: Any,
    filepath: str = DEFAULT_PREFS_PATH,
) -> bool:
    """
    Update a single setting ('think' or 'web') for a channel and persist immediately.
    """
    if channel_id not in prefs:
        prefs[channel_id] = {"think": False, "web": "auto"}
    prefs[channel_id][key] = value
    return save_channel_prefs(prefs, filepath=filepath)
