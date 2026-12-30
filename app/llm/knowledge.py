from __future__ import annotations

import json
import re
from collections.abc import Iterable

from app.config import ROOT

FAQ: dict[str, dict] = {
    entry["id"]: entry for entry in json.loads((ROOT / "data" / "faq.json").read_text(encoding="utf-8"))}


def faq_as_text(ids: Iterable[str] = FAQ) -> str:
    return "\n".join(f"[{i}] Q: {FAQ[i]['question']}\n      A: {FAQ[i]['answer']}" for i in ids)


def cited_ids(text: str) -> list[str]:
    found = []
    for group in re.findall(r"\[([^\]]*)\]", text):
        found += re.findall(r"F\d{2}", group)
    return list(dict.fromkeys(found))
