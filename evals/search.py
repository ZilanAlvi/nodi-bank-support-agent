from __future__ import annotations

import sys
import time
from statistics import median

from app.config import ROOT, Settings
from app.embedding.search import TOP_K, FAQSearch
from app.utils.logs import EventLog
from evals.cases import CASES

LANGUAGES = {"en": "English", "bn": "Bangla", "banglish": "Banglish"}


def first_is_right(found: list[str], expected: list[str]) -> bool:
    return found[0] in expected


def all_found(found: list[str], expected: list[str]) -> bool:
    return set(expected) <= set(found)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    faq_search = FAQSearch(settings, EventLog(None))
    rows = []
    for case in (c for c in CASES if c.cites):
        started = time.perf_counter()
        found = faq_search.search(case.turns[-1])
        rows.append((case, found, round((time.perf_counter() - started) * 1000)))

    lines = [f"Model: `{settings.embedding_model}`, {len(rows)} questions, {time.strftime('%Y-%m-%d %H:%M')}", "",
             f"| Language | First result is right | Right FAQs in the top {TOP_K} |", "| :-- | :-- | :-- |"]
    for lang, name in [*LANGUAGES.items(), (None, "All")]:
        group = [(case, found) for case, found, _ in rows if lang in (None, case.lang)]
        lines.append(f"| {name} | {sum(first_is_right(found, case.cites) for case, found in group)}/{len(group)} "
                     f"| {sum(all_found(found, case.cites) for case, found in group)}/{len(group)} |")
    lines += ["", f"Time for each search, median: {median(ms for *_, ms in rows)} ms", "", "Misses:", ""]
    misses = [f"- **{case.id}** ({case.lang}): {case.turns[-1]} Expected {', '.join(case.cites)}, "
              f"got {', '.join(found)}" for case, found, _ in rows
              if not (first_is_right(found, case.cites) and all_found(found, case.cites))]
    text = "\n".join([*lines, *(misses or ["- none"]), ""])
    (ROOT / "evals" / "results" / "search.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
