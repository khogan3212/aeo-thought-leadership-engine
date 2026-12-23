"""The one schema every source is mapped to before it is stored."""
import re
from datetime import date, datetime

REQUIRED_FIELDS = ["signal_id", "signal_type", "content", "source_type", "source_name", "date"]


def _coerce_date(value) -> str:
    """
    Returns YYYY-MM-DD from a date, a full ISO timestamp, YYYY-MM-DD, an ISO week
    (YYYY-Www, taken as its Monday) or a month (YYYYMM, taken as its first day).
    """
    if not value:
        raise ValueError("Missing date")
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    value = str(value).strip()
    try:
        if week := re.fullmatch(r"(\d{4})-W(\d{2})", value):
            return date.fromisocalendar(int(week.group(1)), int(week.group(2)), 1).isoformat()
        if month := re.fullmatch(r"(\d{4})(\d{2})", value):
            return date(int(month.group(1)), int(month.group(2)), 1).isoformat()
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        raise ValueError(f"Invalid date format: {value}") from None


def normalize_signal(raw_signal: dict) -> dict:
    """Return a copy that follows the schema, or raise ValueError."""
    for field in REQUIRED_FIELDS:
        if field not in raw_signal:
            raise ValueError(f"Missing required field: {field}")
    signal = {"url": None, "weight": None, **raw_signal}
    signal["content"] = str(signal["content"] or "").strip()
    if not signal["content"]:
        raise ValueError("content is empty")
    signal["date"] = _coerce_date(signal["date"])
    signal["metadata"] = signal.get("metadata") if signal.get("metadata") is not None else {}
    if not isinstance(signal["metadata"], dict):
        raise ValueError("metadata must be dict")
    return signal
