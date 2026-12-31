from datetime import datetime, timezone
from typing import Optional


def format_time_remaining(
    due_at: datetime,
    now: Optional[datetime] = None,
    max_units: int = 2,
) -> str:
    """
    Convert a due datetime into a human-readable relative string.
    
    Examples:
        - "in 2 days, 4 hours"
        - "in 45 minutes"
        - "due now"
        - "3 hours, 15 minutes overdue"
    """
    if now is None:
        now = datetime.now(timezone.utc) if due_at.tzinfo else datetime.now()

    delta = due_at - now
    total_seconds = round(delta.total_seconds() / 60) * 60  # Nearest minute, so a new 2h reminder isn't "1 hour, 59 minutes"

    if total_seconds == 0:
        return "due now"

    is_overdue = total_seconds < 0
    remaining = abs(total_seconds)

    units = [
        ("day", 86400),
        ("hour", 3600),
        ("minute", 60),
    ]

    parts = []
    for name, seconds_in_unit in units:
        value, remaining = divmod(remaining, seconds_in_unit)
        if value > 0:
            label = f"{value} {name}{'s' if value != 1 else ''}"
            parts.append(label)
        if len(parts) == max_units:
            break

    formatted = ", ".join(parts)
    return f"{formatted} overdue" if is_overdue else f"in {formatted}"


def trim_reminder_text(
    text: str,
    max_length: int = 60,
    ellipsis: str = "...",
) -> str:
    """
    Normalize whitespace and trim text to a max length on word boundaries.
    """
    # Collapse internal newlines and multiple spaces into single spaces
    cleaned = " ".join(text.split())

    if len(cleaned) <= max_length:
        return cleaned

    cutoff = max_length - len(ellipsis)
    if cutoff <= 0:
        return ellipsis[:max_length]

    # Cut at the last space before the cutoff so words aren't sliced mid-word
    trimmed = cleaned[:cutoff].rsplit(" ", 1)[0]

    # Fallback if a single word is longer than the cutoff
    if not trimmed:
        trimmed = cleaned[:cutoff]

    return f"{trimmed}{ellipsis}"


def format_reminder_summary(
    title: str,
    due_at: datetime,
    max_length: int = 50,
    now: Optional[datetime] = None,
) -> str:
    """
    Combine trimmed reminder text with its human-readable due status.
    """
    short_title = trim_reminder_text(title, max_length=max_length)
    time_status = format_time_remaining(due_at, now=now)
    return f"{short_title} ({time_status})"


if __name__ == "__main__":
    from datetime import timedelta

    current_time = datetime.now()
    sample_due = current_time + timedelta(days=1, hours=5, minutes=32)
    overdue_due = current_time - timedelta(hours=2, minutes=10)

    print(format_reminder_summary("Submit quarterly tax documents and receipts to accountant", sample_due))
    # Output: Submit quarterly tax documents and receipts to... (in 1 day, 5 hours)

    print(format_reminder_summary("Call dentist", overdue_due))
    # Output: Call dentist (2 hours, 10 minutes overdue)
