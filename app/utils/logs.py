from __future__ import annotations

import json
import re
import threading
from collections.abc import Collection
from datetime import datetime, timezone
from pathlib import Path

from app.utils.text import AMOUNT, ascii_digits, numbers_in

_PHONE = re.compile(r"(?<!\d)(?:\+?88[ \-]?)?01[3-9](?:[ \-.]{0,2}\d){8}(?!\d)")
_ACCOUNT = re.compile(r"(?<!\d)\d(?:[ \-.]{0,2}\d){9}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)\d(?:[ \-.]{0,2}\d){5,}(?!\d)")

_SAFE_KEYS = {"ts", "event", "conversation_id", "handoff_id", "created_at"}
_SECRET_KEYS = {"otp", "available_balance", "card_last4"}


def _hide_balances(text: str, balances: Collection[float]) -> str:
    def replace(match: re.Match) -> str:
        is_balance = any(abs(number - balance) < 1 for number in numbers_in(match.group(0)) for balance in balances)
        return "[BALANCE]" if is_balance else match.group(0)

    return AMOUNT.sub(replace, text)


def mask(text: str, balances: Collection[float] = ()) -> str:
    text = _hide_balances(ascii_digits(text), balances)
    text = _PHONE.sub("[PHONE]", text)
    text = _ACCOUNT.sub("[ACCOUNT]", text)
    return _LONG_NUMBER.sub("[NUMBER]", text)


def mask_value(value, key: str | None = None, balances: Collection[float] = ()):
    if key in _SAFE_KEYS:
        return value
    if key in _SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: mask_value(v, k, balances) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_value(item, balances=balances) for item in value]
    if isinstance(value, str):
        return mask(value, balances)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= 100_000:
        return mask(str(value))
    return value


class EventLog:
    def __init__(self, path: str | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, *, balances: Collection[float] = (), **fields) -> dict:
        record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **mask_value(fields, balances=balances)}
        if self.path:
            with self._lock, self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        return record
