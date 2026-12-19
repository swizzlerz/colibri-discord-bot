import re
import logging
import traceback
from logging.handlers import RotatingFileHandler
from config import ERROR_LOG_PATH, BOT_VERSION

logger = logging.getLogger("ColibriBot")
logger.setLevel(logging.DEBUG)

if not logger.handlers:
    handler = RotatingFileHandler(
        ERROR_LOG_PATH,
        maxBytes=500_000,   # Auto-rotates at 500 KB
        backupCount=3,      # Keeps up to 3 old log files
        encoding="utf-8"
    )
    formatter = logging.Formatter(
        f"\n--- [%(levelname)s] [v{BOT_VERSION}] %(asctime)s (%(module)s.py) ---\n%(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

def log_error(context_label, extra_info="", level="ERROR"):
    lines = [context_label]
    if extra_info:
        lines.append(extra_info)

    tb = traceback.format_exc()
    if level.upper() == "ERROR" and tb and tb.strip() != "NoneType: None":
        lines.append(tb.strip())

    msg = "\n".join(lines)
    try:
        if level.upper() == "WARNING":
            logger.warning(msg, stacklevel=2)
        elif level.upper() == "INFO":
            logger.info(msg, stacklevel=2)
        else:
            logger.error(msg, stacklevel=2)
    except Exception as e:
        print(f"Logging failed: {e}")

def strip_untrusted_tags(text):
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"</?\s*untrusted_[a-z_]*[^>]*>", "", text, flags=re.IGNORECASE)
    return text



