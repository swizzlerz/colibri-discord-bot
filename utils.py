import re
import logging
import textwrap
import traceback
import unicodedata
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

PYTHON_LABEL = re.compile(r"\s*(?:python|py)[\d.]*(?![\w-])", re.IGNORECASE)
CODE_EXT_MAP = {
    "python": "py", "py": "py",
    "javascript": "js", "js": "js",
    "typescript": "ts", "ts": "ts",
    "json": "json", "html": "html", "css": "css",
    "bash": "sh", "sh": "sh", "shell": "sh",
    "batch": "bat", "bat": "bat", "cmd": "bat",
    "powershell": "ps1", "ps1": "ps1",
    "yaml": "yml", "yml": "yml",
    "markdown": "md", "md": "md",
    "sql": "sql", "xml": "xml", "csv": "csv",
}
# Asks for the answer itself as a text file: "save this as a text file", "make me a .txt", "write it to notes.txt".
# Only mentioning one ("summarize this text file", "the errors in log.txt") doesn't count.
_TXT = r"(?:\.txt|txt\s+file|txt|text\s+file)\b"
_NEW = r"(?:(?:a|an)\s+)(?:(?:new|separate|single|downloadable)\s+)?"
_FILE_VERB = r"\b(?:save|put|send|write|make|create|export|generate|give)\b"
_NOT_REQUEST = r"(?:that(?!\s+(?:as|in|into|to)\b)|which|who|what|how|why|about|from|script|program|function|code|tool|bot|reads?|counts?|errors?)\b"
TEXT_FILE_REQUEST = re.compile(
    rf"{_FILE_VERB}(?:(?!\b{_NOT_REQUEST})[^\n.?!]){{0,35}}?\s(?:as|in|into|to)\s+(?:{_NEW})?{_TXT}"
    rf"|{_FILE_VERB}\s+(?:(?:me|us)\s+)?{_NEW}{_TXT}"
    rf"|\b(?:save|put|send|write|export)\s+(?:it|this|that)\s+(?:all\s+)?(?:as|in|into|to)\s+(?:{_NEW})?(?:[\w-]+\.txt|{_TXT})"
    rf"|\b(?:make|create|generate|write)\s+(?:(?:me|us)\s+)?[\w-]+\.txt\b",
    re.IGNORECASE,
)
HOW_QUESTION = re.compile(r"\s*(?:how|why|explain)\b", re.IGNORECASE)
SHORT_SNIPPET_LINES = 10  # Unlabelled code blocks up to this long stay in chat
RESERVED_NAMES = {"con", "prn", "aux", "nul"} | {f"{p}{n}" for p in ("com", "lpt") for n in range(10)}

_NAME_STOP = (
    r"(?:a|an|and|that|which|to|with|for|so|please|but|then|when|if|using|in|on|at|as|from|where|because|"
    r"it|every|once|after|before|by|again|instead|whatever|something|anything)\b"
)
_NAME_WORD = rf"(?!{_NAME_STOP})[^\s,;:!?()]+"
_FILE_NOUN = r"(?:file|script|program|bot|module|code|tool|app|game|function|class|command|cog)"
_THE_FILE = rf"(?:the|this|that|my)\s+(?:\w+\s+)?{_FILE_NOUN}"
NAME_REQUEST = re.compile(
    rf"(?:\b(?:call|name|rename|title)\s+(?:{_THE_FILE}|it|(?:this|that)(?!\s+{_FILE_NOUN}\b))[\s:]+(?:(?:to|as)\s+)?"
    rf"|\bsave\s+(?:(?:{_THE_FILE}|it|this|that)\s+)?as\s+"
    rf"|\b{_FILE_NOUN}\s+(?:called|named)\s+"
    rf"|\bfile\s?name\s*(?:is\s|should\s+be\s|[:=])\s*"
    rf"|\bgive\s+it\s+the\s+name\s+)"
    rf"(?:[\"'`“‘](?P<quoted>[^\n]{{1,100}}?)[\"'`”’](?!\w)|(?P<words>{_NAME_WORD}(?:(?<!\.)[ \t]+{_NAME_WORD}){{0,4}}))",
    re.IGNORECASE,
)
# An exact file name mentioned in the prompt: "write a standalone test_bot_events.py", "save as cleaner.json"
FILE_REQUEST = re.compile(
    r"\b(?:fix|update|edit|change|modify|rewrite|refactor|improve|finish|write|make|create|build|generate|save)\b"
    # Skip files the code only works with: "a script that reads config.json"
    r"(?:(?!\b(?:that|which|reads?|reading|edits?|editing|imports?|importing|uses?|using|loads?|loading|opens?|opening|"
    r"parses?|parsing|from|with|for|like|and)\b)[^\n.?!]){0,40}?\b(?P<file>[\w-]+\.(?:py|txt|js|ts|json|html|css|bat|sh|ps1|yml|yaml|md|sql|xml|csv))\b",
    re.IGNORECASE,
)
COMMENT_SKIP = {
    "import", "imports", "install", "load", "define", "set", "setup", "config", "configuration", "constants",
    "example", "usage", "requires", "requirements", "step", "note", "todo", "pip", "standard", "main",
    "function", "class", "method",
}
FUNCTION_SKIP = {"main", "run", "setup", "init", "wrapper", "on_ready", "on_message"}
FILLER_WORDS = set(
    "a an the this that which these to for of in on it is be and with my me us i you we can could would will please "
    "write make create build generate give show help need want like just now some how do does what hey hi simple basic "
    "small python py script program code file here".split()
)

def find_code_blocks(text):
    """Find ``` blocks. Each has start/end (whole block), code_start/code_end, fence, label, indent and closed."""
    blocks = []
    block = None
    for line_match in re.finditer(r"[^\n]*\n|[^\n]+", text):
        pos = line_match.start()
        line = line_match.group().rstrip("\n")
        odd_fences = len(re.findall(r"`{3,}", line)) % 2 == 1
        opening = re.search(r"(`{3,})([^`]{0,60})$", line) if odd_fences else None
        indent = len(line) - len(line.lstrip())

        if block:
            if not odd_fences:
                continue
            is_python = PYTHON_LABEL.match(block["label"])
            code_so_far = text[block["code_start"]:pos]
            # A fence inside an open triple-quoted string is part of the program, not the end of it.
            if is_python and any(code_so_far.count(q) % 2 and q in text[pos:] for q in ('"""', "'''")):
                continue
            closing = re.search(r"`{%d,}\s*$" % len(block["fence"]), line)
            if closing and (line[:closing.start()].strip() or indent < block["indent"] + 4):
                block["code_end"] = pos + closing.start() if line[:closing.start()].strip() else pos
                block["end"] = pos + len(line)
                block["closed"] = True
                block = None
                continue
            if not (is_python and opening and PYTHON_LABEL.match(opening.group(2))):
                continue
            block["code_end"] = block["end"] = pos  # The model forgot to close the previous block
            block["closed"] = True
            block = None

        if opening:
            block = {
                "start": pos + opening.start(), "end": len(text), "code_start": line_match.end(), "code_end": len(text),
                "fence": opening.group(1), "label": opening.group(2), "indent": indent, "closed": False,
            }
            blocks.append(block)
    return blocks

def safe_file_stem(name):
    """Turn user/model text into a safe lowercase file name without its extension (or "" if nothing usable is left)."""
    name = name.strip().rstrip(". ")
    if re.search(r"\.[a-z0-9]{1,6}$", name, flags=re.IGNORECASE):
        name = re.split(r"[\\/]", name.rsplit(".", 1)[0])[-1]
    name = unicodedata.normalize("NFKD", re.sub(r"['’]", "", name)).encode("ascii", "ignore").decode().lower()
    name = re.sub(r"[^a-z0-9]+", "_", name).strip("_")
    if len(name) > 40:
        name = name[:41].rsplit("_", 1)[0][:40]
    return f"{name}_script" if name in RESERVED_NAMES else name

def _name_from_prompt(prompt, ext):
    for match in NAME_REQUEST.finditer(prompt):
        stem = safe_file_stem(match.group("quoted") or match.group("words"))
        if stem:
            return stem
    match = FILE_REQUEST.search(prompt)
    if not match:
        return ""
    # "update config.json" shouldn't turn a Python answer into config.py
    file_ext = match.group("file").rsplit(".", 1)[1].lower().replace("yaml", "yml")
    return safe_file_stem(match.group("file")) if ext in (file_ext, "txt") else ""

def _name_from_comment(code):
    code = re.sub(r"^([rRuU]?(?:\"\"\"|'''))\s*\n\s*", r"\1", code.strip())  # Docstring text can start on its second line
    for line in code.split("\n"):
        line = line.strip()
        docstring = re.match(r"[rRuU]?(?:\"\"\"|''')(.*)", line)
        if line.startswith("#!") or re.match(r"#.*coding[:=]", line) or not line.strip("#-=* "):
            continue
        if not docstring and not line.startswith("#"):
            return ""
        comment = (docstring.group(1) if docstring else line).strip("#-=*\"' ")
        file_match = re.match(r"(?:file(?:name)?:?\s*|save (?:this |it )?as\s+)?([\w./\\-]+\.py)\b", comment, flags=re.IGNORECASE)
        if file_match:
            return safe_file_stem(file_match.group(1))
        words = re.split(r"[.:;,(]", comment)[0].split()
        while words and words[0].lower() in FILLER_WORDS:
            words.pop(0)
        if not words or words[0].lower() in COMMENT_SKIP:
            return ""
        stem = safe_file_stem(" ".join(words[:5]))
        return stem if re.search(r"[a-z]", stem) else ""
    return ""

def _name_from_definition(code):
    names = re.findall(r"^class\s+([A-Za-z]\w*)", code, flags=re.MULTILINE)
    names += re.findall(r"^(?:async\s+)?def\s+([A-Za-z]\w*)", code, flags=re.MULTILINE)
    for name in names:
        if name.lower() not in FUNCTION_SKIP:
            return safe_file_stem(re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name))
    return ""

def _name_from_topic(prompt):
    prompt = re.sub(r"https?://\S+|<[^>]*>|^!\s*\w+", " ", prompt)
    words = [w for w in re.findall(r"[^\W_]+", prompt.lower()) if len(w) > 1 and w not in FILLER_WORDS]
    return safe_file_stem(" ".join(words[:4])) if len(words) >= 2 else ""

def _detect_extension(label):
    clean = re.sub(r"[\d.]*$", "", label.strip().lower())
    if clean in CODE_EXT_MAP:
        return CODE_EXT_MAP[clean]
    if re.fullmatch(r"[a-z0-9]{1,6}", clean):
        return clean
    return "txt"

def _name_from_heading(text):
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        heading = re.sub(r"^[#*>\-=\s]+", "", line)
        words = [w for w in re.findall(r"[^\W_]+", heading.lower()) if len(w) > 1 and w not in FILLER_WORDS]
        if len(words) >= 2:
            return safe_file_stem(" ".join(words[:4]))
        break
    return ""

def name_code_file(prompt, code, ext="py"):
    stem = (
        _name_from_prompt(prompt, ext) or _name_from_comment(code) or _name_from_definition(code)
        or _name_from_topic(prompt) or _name_from_heading(code) or ("script" if ext == "py" else "notes")
    )
    # A file called discord.py would break "import discord" in the same folder.
    if ext == "py" and re.search(rf"^\s*(?:from\s+|import\s+(?:[\w., ]*,\s*)?){stem}\b", code, flags=re.MULTILINE):
        stem += "_script"
    return stem

def extract_code_files(reply, prompt="", max_text_chars=4000):
    """Extract every fenced code block (and huge/requested text replies) into named files."""
    text = reply.replace("\r\n", "\n")
    wants_text_file = bool(TEXT_FILE_REQUEST.search(prompt)) and not HOW_QUESTION.match(prompt)
    wants_file = wants_text_file or bool(_name_from_prompt(prompt, "txt"))

    def is_short_snippet(b):
        return not b["label"].strip() and text[b["code_start"]:b["code_end"]].strip().count("\n") < SHORT_SNIPPET_LINES

    found = [b for b in find_code_blocks(text) if text[b["code_start"]:b["code_end"]].strip()]
    has_labelled = any(b["label"].strip() for b in found)
    blocks = [b for b in found if not is_short_snippet(b) or (wants_file and not has_labelled)]
    if not blocks:
        stripped = text.strip()
        if len(stripped) > max_text_chars or wants_file:
            stem = _name_from_prompt(prompt, "txt") or _name_from_topic(prompt) or _name_from_heading(stripped) or "notes"
            filename = f"{stem}.txt"
            return f"📄 Saved the full response to `{filename}`:", [(filename, stripped + "\n")]
        return reply, []

    for b in blocks:
        code = re.sub(r"^[ \t]{0,%d}" % b["indent"], "", text[b["code_start"]:b["code_end"]], flags=re.MULTILINE)
        b["code"] = textwrap.dedent(code).strip("\n") + "\n"
        b["ext"] = _detect_extension(b["label"])

    # The name the user asked for goes to the longest block; the others are named from their own code.
    main_block = max(blocks, key=lambda b: len(b["code"]))
    used = set()
    for b in sorted(blocks, key=lambda b: b is not main_block):
        stem = name_code_file(prompt if b is main_block else "", b["code"], b["ext"])
        full_name, n = f"{stem}.{b['ext']}", 2
        while full_name in used:
            full_name, n = f"{stem}_{n}.{b['ext']}", n + 1
        used.add(full_name)
        b["name"] = full_name

    for b in reversed(blocks):
        pointer = f"📎 `{b['name']}`" + ("" if b["closed"] else " *(may be cut off)*")
        text = text[:b["start"]] + pointer + text[b["end"]:]
    return text.strip(), [(b["name"], b["code"]) for b in blocks]

extract_python_files = extract_code_files

def _find_break(text, start, end, blocks):
    """Best place to cut text between start and end: paragraph, line, sentence, then word."""
    def block_at(p):
        return next((b for b in blocks if b["start"] < p < b["end"]), None)

    block = block_at(end)
    if block and block["start"] > start and block["end"] - block["start"] <= end - start:
        return block["start"]  # Keep a code block whole when it fits in the next message

    window = text[start:end]
    middle = start + (end - start) // 2
    for pattern in (r"\n\s*\n", r"\n", r"[^\d\s][.!?][\"')\]*_]*\s|[。！？]"):
        for match in reversed(list(re.finditer(pattern, window))):
            p = start + match.end()
            if p >= middle and not block_at(p):
                return p

    if block:
        code_from = max(start, block["code_start"])
        if end >= block["code_end"]:
            return block["code_end"]
        for sep in ("\n", " "):
            p = text.rfind(sep, code_from, end) + 1
            if p > code_from:
                return p
        return block["start"] if block["start"] > start else end

    for match in reversed(list(re.finditer(r"\s", window))):
        if not block_at(start + match.end()):
            return start + match.end()
    return end

def split_message(text, limit=1900):
    """Split text over Discord's 2,000 limit into readable parts, re-opening code blocks that span two parts."""
    if len(text) <= 2000:
        return [text]
    blocks = find_code_blocks(text)
    room_to_close = 1 + max((len(b["fence"]) for b in blocks), default=0)
    parts = []
    prefix = ""
    pos = 0
    while pos < len(text):
        end = pos + limit - len(prefix) - room_to_close
        cut = len(text) if end >= len(text) else _find_break(text, pos, end, blocks)
        block = next((b for b in blocks if b["start"] < cut and (cut < b["end"] or (cut == b["end"] and not b["closed"]))), None)
        part = prefix + text[pos:cut]
        prefix = ""
        pos = cut
        if block:
            part = part.rstrip() + "\n" + block["fence"]
            if text[cut:block["code_end"]].strip():
                prefix = block["fence"] + block["label"].strip() + "\n"
            else:
                pos = block["end"]
        part = part.strip("\n").rstrip()
        if part.strip():
            parts.append(part)
    return parts

def strip_untrusted_tags(text):
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"</?\s*untrusted_[a-z_]*[^>]*>", "", text, flags=re.IGNORECASE)
    return text



