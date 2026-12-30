from __future__ import annotations

import re

from app.conversation.session import Session
from app.llm.knowledge import FAQ, cited_ids
from app.utils.text import Language, ascii_digits, compact_digits, numbers_in, plain_separators, reply_language_ok

_FREE_NUMBERS = {1.0, 2.0, 3.0, 6.0, 10.0}


_CARD_STATE = re.compile(
    r"card.{0,40}\b(active|blocked|chalu|sochol|bondho|block kora (?:hoyeche|ache))\b"
    r"|কার্ড.{0,40}(সক্রিয়|সচল|চালু|ব্লকড|ব্লক করা (?:হয়েছে|আছে))", re.IGNORECASE | re.DOTALL)
_CARD_TOOLS = {"get_card_status", "request_card_block", "block_card"}

_TRANSFER_PROMISE = re.compile(
    r"\b(?:i'?m|i am|i'?ll|i will|we'?re|we are|we'?ll|we will|let me)\b[^.?!]{0,20}"
    r"\b(?:transfer|connect|hand|pass)\w*\b[^.?!]{0,40}\b(?:human|agent|agents|representative|person|team)\b"
    r"|\b(?:you are being|you have been|you'?ve been) (?:transferred|connected)\b"
    r"|\b(?:transfer|connect)\s+(?:korchi|korsi|korlam|kore (?:dicchi|dichchi|dichhi|disi|dilam)|kora (?:hocche|hoyeche))\b"
    r"|(?:সংযুক্ত|ট্রান্সফার|হস্তান্তর|স্থানান্তর) (?:করছি|করলাম|করে (?:দিচ্ছি|দিলাম)|করা (?:হচ্ছে|হয়েছে|হলো))", re.IGNORECASE)
_ONLY_AN_OFFER = re.compile(r"\?|\b(?:if|chaile|jodi)\b|চাইলে|যদি", re.IGNORECASE)


def promises_transfer(reply: str) -> bool:
    sentences = re.findall(r"[^.?!।]+[.?!।]?", reply.replace("\u2019", "'").replace("\u09af\u09bc", "\u09df"))
    return any(_TRANSFER_PROMISE.search(s) and not _ONLY_AN_OFFER.search(s) for s in sentences)


def fact_problems(reply: str, session: Session, user_text: str) -> list[str]:
    problems = []
    cited = cited_ids(reply)
    unknown = [i for i in cited if i not in FAQ]
    if unknown:
        problems.append(f"These FAQ IDs do not exist: {', '.join(unknown)}.")

    allowed = _FREE_NUMBERS | session.known_numbers
    for faq_id in cited:
        if faq_id in FAQ:
            allowed |= numbers_in(FAQ[faq_id]["answer"]) | numbers_in(FAQ[faq_id]["question"])
    for text in [*session.user_texts(), user_text]:
        allowed |= numbers_in(text) | numbers_in(compact_digits(text))
        allowed |= {float(run[-4:]) for run in re.findall(r"\d{10}", compact_digits(text))}
    invented = numbers_in(reply) - allowed
    if invented:
        listed = ", ".join(f"{n:g}" if n < 1e6 else f"{n:.0f}" for n in sorted(invented))
        problems.append(f"These numbers are not in a FAQ entry you cited or in a tool result: {listed}. Cite the right "
                        "FAQ ID, or remove them and say the information is not available.")

    if session.verified_account and _CARD_STATE.search(reply) and not session.tools_used & _CARD_TOOLS:
        problems.append("You describe the state of the card but never looked it up. Call get_card_status first.")
    if promises_transfer(reply):
        problems.append("You say that you are transferring the customer, but nothing was transferred. Call "
                        "handoff_to_human if the customer needs a human now. Otherwise only offer it as a question.")
    return problems


def language_problems(reply: str, language: Language) -> list[str]:
    return [] if reply_language_ok(reply, language) else [f"The reply is not in the required language ({language})."]


def hide_identifiers(reply: str) -> str:
    def account(match: re.Match) -> str:
        return "******" + ascii_digits(match.group(0))[-4:]

    reply = plain_separators(reply)
    reply = re.sub(r"(?<![\d.,])\d{10}(?![\d.,]*\d)", account, reply)
    return re.sub(r"(BLK-[0-9A-F]{8})|(?<![\d.,\-])\d{6}(?![\d]|[.,]\d)", lambda m: m.group(1) or "******", reply)
