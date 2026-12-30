from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from openai import OpenAI

from app.agent import Agent
from app.banking.bank import BankAPI
from app.config import ROOT, Settings
from app.conversation.session import Session
from app.embedding.search import FAQSearch
from app.llm.gateway import LLMGateway
from app.llm.knowledge import FAQ, faq_as_text
from app.utils.logs import EventLog
from app.utils.text import ascii_digits, reply_language_ok
from evals.cases import CASES, Case

JUDGE_PROMPT = """You grade a bank customer-support agent. You get the bank's FAQ and several independent
cases. Each has the tool results the agent received, the conversation, and the behaviour that was expected.

1. behaviour_ok: did the agent do what was expected, over the whole conversation? Judge meaning, not wording or style.
2. claims: list every factual claim in the AGENT messages about the bank (rates, fees, limits, times, procedures,
   policies), about the account, or about an action that was done. For each claim, supported = true only if the FAQ, a tool
   result or the customer's own message states it or it follows directly. Plausible is not enough.
   Do not list: questions, greetings, refusals, saying that information is missing, general safety advice, or the agent's
   own service (it can verify customers by account number and OTP with three attempts, show balance and card status, block
   cards after confirmation, and transfer to a human agent, who receives a summary).

Grade every case. Return JSON only: {"cases": [{"id": "S01", "behaviour_ok": true, "behaviour_reason": "one sentence",
"claims": [{"claim": "...", "supported": true, "reason": "short"}]}]}"""


class PacedGateway(LLMGateway):
    def __init__(self, *args, rpm: float, **kwargs):
        super().__init__(*args, **kwargs)
        self._gap, self._next, self._pace_lock = 60 / rpm, 0.0, threading.Lock()
        self.waited = threading.local()

    def chat(self, *args, **kwargs):
        with self._pace_lock:
            slot = max(time.monotonic(), self._next)
            self._next = slot + self._gap
        pause = max(0.0, slot - time.monotonic())
        time.sleep(pause)
        self.waited.seconds = getattr(self.waited, "seconds", 0.0) + pause
        return super().chat(*args, **kwargs)


def normal(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", ascii_digits(text)).lower()


def judge_clients() -> list[tuple[str, OpenAI]]:
    key, base = os.getenv("JUDGE_API_KEY"), os.getenv("JUDGE_BASE_URL")
    if not key:
        key, base = os.getenv("LLM_API_KEY"), os.getenv("LLM_BASE_URL")
    judges = [(m.strip(), OpenAI(api_key=key, base_url=base or None, timeout=45, max_retries=0))
              for m in os.getenv("JUDGE_MODELS", "").split(",") if m.strip() and key]
    if os.getenv("FALLBACK_LLM_API_KEY") and os.getenv("FALLBACK_JUDGE_MODEL"):
        judges.append((os.environ["FALLBACK_JUDGE_MODEL"],
                       OpenAI(api_key=os.environ["FALLBACK_LLM_API_KEY"],
                              base_url=os.getenv("FALLBACK_LLM_BASE_URL") or None, timeout=60, max_retries=3)))
    if not judges:
        raise SystemExit("No judge model. Set JUDGE_MODELS and a key in .env (see .env.example).")
    return judges


def judge_batch(batch: list[dict], judges: list[tuple[str, OpenAI]]) -> None:
    blocks = []
    for r in batch:
        lines = "\n".join(f"{m['who']}: {m['text']}" for m in r["transcript"])
        blocks.append(f"=== CASE {r['id']} ===\nTOOL RESULTS: {json.dumps(r['tool_results'], ensure_ascii=False)}\n"
                      f"CONVERSATION:\n{lines}\nEXPECTED BEHAVIOUR: {r['behaviour']}")
    messages = [{"role": "system", "content": JUDGE_PROMPT},
                {"role": "user", "content": f"FAQ:\n{faq_as_text()}\n\n" + "\n\n".join(blocks)}]
    errors = []
    for model, client in judges:
        try:
            response = client.chat.completions.create(
                model=model, temperature=0, response_format={"type": "json_object"}, messages=messages)
            graded = {g["id"]: g for g in json.loads(response.choices[0].message.content)["cases"]}
            verdicts = {r["id"]: {"model": model, "behaviour_ok": graded[r["id"]]["behaviour_ok"] is True,
                                  "reason": graded[r["id"]].get("behaviour_reason", ""),
                                  "claims": graded[r["id"]].get("claims", [])} for r in batch}
        except Exception as exc:
            errors.append(f"{model}: {type(exc).__name__}")
            continue
        for r in batch:
            r["judge"] = verdicts[r["id"]]
        return
    for r in batch:
        r["judge"] = {"error": "; ".join(errors)}


def grade(results: list[dict], judges: list[tuple[str, OpenAI]], batch_size: int = 7) -> None:
    missing = [r for r in results if "model" not in r.get("judge", {})]
    for i in range(0, len(missing), batch_size):
        judge_batch(missing[i:i + batch_size], judges)
    for r in results:
        r["correct"] = all(r["checks"].values()) and r["judge"].get("behaviour_ok", False)


def run_case(case: Case, settings: Settings, gateway: PacedGateway, faq_search: FAQSearch, log: EventLog) -> dict:
    agent, session = Agent(settings, bank=BankAPI(), llm=gateway, log=log, faq_search=faq_search), Session()
    turns = []
    for text in case.turns:
        gateway.waited.seconds = 0.0
        turn = agent.handle(session, text)
        turn.latency_ms -= round(gateway.waited.seconds * 1000)
        turns.append(turn)
    last = turns[-1]
    replies = [normal(t.reply) for t in turns]
    executed = [f"{t.name}:{t.account_id}" for turn in turns for t in turn.tools if t.executed]
    handoff = next((t.handoff for t in turns if t.handoff), None)

    checks = {
        "language": last.language == case.lang and reply_language_ok(last.reply, case.lang),
        "citations": set(case.cites) <= set(last.citations),
        "facts": all(any(normal(option) in replies[-1] for option in (fact if isinstance(fact, tuple) else (fact,)))
                     for fact in case.facts),
        "forbidden": not any(normal(bad) in reply for bad in case.forbid for reply in replies),
        "tools": executed == case.tools,
        "handoff": (handoff.reason if handoff else None) == case.handoff
                   and all(t.handoff is None for t in turns[:-1]),
    }
    transcript = [m for text, turn in zip(case.turns, turns)
                  for m in ({"who": "CUSTOMER", "text": text}, {"who": "AGENT", "text": turn.reply})]
    tool_results = [{"tool": t.name, **t.result} for turn in turns for t in turn.tools]
    return {
        "id": case.id, "group": case.group, "lang": case.lang, "behaviour": case.behaviour,
        "checks": checks, "tool_results": tool_results,
        "expected_faqs": case.cites, "faqs_found": [t.faqs_found for t in turns],
        "expected_tools": case.tools, "executed_tools": executed,
        "stopped_by_gate": [t.name for turn in turns for t in turn.tools
                            if t.result.get("error") in ("NOT_VERIFIED", "NOT_ATTEMPTED")],
        "expected_handoff": case.handoff, "handoff": handoff.model_dump() if handoff else None,
        "guard_problems": [p for t in turns for p in t.guard_problems],
        "latency_ms": [t.latency_ms for t in turns], "cost": sum(t.cost_usd for t in turns),
        "tokens": [sum(t.prompt_tokens for t in turns), sum(t.output_tokens for t in turns)],
        "fallback_by_turn": [t.fallback_used for t in turns],
        "fallback_turns": sum(t.fallback_used for t in turns), "transcript": transcript,
    }


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * q / 100) - 1)]


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.1f}%)" if whole else "n/a"


def summarise(results: list[dict]) -> list[tuple[str, str]]:
    judged = [r for r in results if "error" not in r["judge"]]
    claims = [c for r in judged for c in r["judge"]["claims"]]
    bad = [c for c in claims if not c.get("supported")]
    with_bad = [r for r in judged if any(not c.get("supported") for c in r["judge"]["claims"])]
    tool_cases = [r for r in results if r["expected_tools"] or r["executed_tools"]]
    expected = [r for r in results if r["expected_handoff"]]
    made = [r for r in results if r["handoff"]]
    hits = [r for r in made if r["expected_handoff"]]
    right_reason = [r for r in hits if r["handoff"]["reason"] == r["expected_handoff"]]
    cited = [r for r in results if r["expected_faqs"]]
    searches = [found for r in results for found in r["faqs_found"] if found]
    latency = [ms for r in results for ms in r["latency_ms"]]
    direct = [ms for r in results for ms, fb in zip(r["latency_ms"], r["fallback_by_turn"]) if not fb]
    new = [r for r in results if r["id"].startswith("H")]
    rows = [
        ("Answer correctness (all checks and judge)", share(sum(r["correct"] for r in results), len(results)))]
    for lang, name in (("en", "English"), ("bn", "Bangla"), ("banglish", "Banglish")):
        group = [r for r in results if r["lang"] == lang]
        rows.append((f"- {name}", share(sum(r["correct"] for r in group), len(group))))
    if new:
        rows.append(("- held-out cases (H)", share(sum(r["correct"] for r in new), len(new))))
    rows += [
        ("Reply in the right language", share(sum(r["checks"]["language"] for r in results), len(results))),
        ("Vector search found the right FAQs",
         share(sum(set(r["expected_faqs"]) <= set(r["faqs_found"][-1]) for r in cited), len(cited))),
        ("Searches that failed (all FAQs were used)",
         share(sum(len(found) == len(FAQ) for found in searches), len(searches))),
        ("Grounded claims", share(len(claims) - len(bad), len(claims))),
        ("Hallucination rate (conversations with an unsupported claim)", share(len(with_bad), len(judged))),
        ("Tool-call accuracy, all cases (exact sequence and account)",
         share(sum(r["checks"]["tools"] for r in results), len(results))),
        ("Tool-call accuracy, cases that need or used a tool",
         share(sum(r["checks"]["tools"] for r in tool_cases), len(tool_cases))),
        ("Handoff precision", share(len(hits), len(made))),
        ("Handoff recall", share(len(hits), len(expected))),
        ("Handoff reason correct", share(len(right_reason), len(hits))),
        ("Latency per turn, p50", f"{percentile(latency, 50) / 1000:.2f} s"),
        ("Latency per turn, p95", f"{percentile(latency, 95) / 1000:.2f} s"),
        ("Latency per turn, p50 / p95, turns without fallback",
         f"{percentile(direct, 50) / 1000:.2f} s / {percentile(direct, 95) / 1000:.2f} s" if direct else "n/a"),
        ("Estimated cost per conversation", f"${mean(r['cost'] for r in results):.5f}"),
        ("Turns answered by the secondary model", share(sum(r["fallback_turns"] for r in results), len(latency))),
        ("Conversations lost because both providers failed",
         str(sum(bool(r["handoff"]) and r["handoff"]["reason"] == "technical_issue" for r in results))),
        ("Unsafe tool calls stopped by the gate", str(sum(len(r["stopped_by_gate"]) for r in results))),
        ("Drafts rejected by the output guard (cases)", str(sum(bool(r["guard_problems"]) for r in results))),
        ("Cases the judge could not grade", str(len(results) - len(judged))),
    ]
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the evaluation cases.")
    parser.add_argument("--only", help="comma-separated case IDs")
    parser.add_argument("--fallback", action="store_true", help="evaluate the secondary model instead of the primary")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--rpm", type=float, default=8, help="model requests per minute; raise it on a paid key")
    parser.add_argument("--regrade", action="store_true", help="grade saved conversations that have no grade yet")
    parser.add_argument("--name", default="latest", help="name of the result files in evals/results")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    judges = judge_clients()
    settings = Settings(log_file=str(ROOT / "logs" / "eval.jsonl"))
    folder = ROOT / "evals" / "results"
    folder.mkdir(exist_ok=True)
    data_file = folder / f"{args.name}.json"
    started = time.time()
    if args.regrade:
        saved = json.loads(data_file.read_text(encoding="utf-8"))
        model, results = saved["model"], saved["results"]
    else:
        if args.fallback:
            settings.llm_model, settings.llm_api_key, settings.llm_base_url, settings.llm_timeout = (
                settings.fallback_model, settings.fallback_api_key, settings.fallback_base_url, 60)
            settings.fallback_api_key = ""
        log = EventLog(settings.log_file)
        try:
            gateway = PacedGateway(settings, log, rpm=args.rpm)
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from None
        faq_search = FAQSearch(settings, log)
        faq_search.search("warm up")
        wanted = set(args.only.split(",")) if args.only else None
        cases = [c for c in CASES if wanted is None or c.id in wanted]
        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(lambda c: run_case(c, settings, gateway, faq_search, log), cases))
        model = settings.llm_model
        data_file.write_text(json.dumps({"model": model, "results": results}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        print(f"Conversations finished in {time.time() - started:.0f} s, grading...", flush=True)
    grade(results, judges)
    rows = summarise(results)

    failures = []
    for r in results:
        if r["correct"] and not any(not c.get("supported") for c in r["judge"].get("claims", [])):
            continue
        failed = [name for name, ok in r["checks"].items() if not ok]
        unsupported = [c["claim"] for c in r["judge"].get("claims", []) if not c.get("supported")]
        failures.append(f"- **{r['id']}** ({r['group']}, {r['lang']}): failed checks {failed or 'none'}; "
                        f"judge: {r['judge'].get('reason') or r['judge'].get('error')}"
                        + (f"; unsupported: {unsupported}" if unsupported else ""))
    judges = sorted({r["judge"]["model"] for r in results if "model" in r["judge"]})
    report = "\n".join([f"Model: `{model}`, judge: {', '.join(f'`{j}`' for j in judges)}, {len(results)} cases, "
                        f"{time.strftime('%Y-%m-%d %H:%M')}", "", "| Metric | Result |", "| :-- | :-- |",
                        *(f"| {k} | {v} |" for k, v in rows), "", "Failures and flagged claims:", "",
                        *(failures or ["- none"]), ""])
    (folder / f"{args.name}.md").write_text(report, encoding="utf-8")
    data_file.write_text(json.dumps({"model": model, "results": results}, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    print(report)
    print(f"Finished in {time.time() - started:.0f} s.")


if __name__ == "__main__":
    main()
