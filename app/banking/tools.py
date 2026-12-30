from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from app.banking.bank import BankAPI
from app.conversation.handoff import MODEL_REASONS
from app.conversation.session import MAX_OTP_FAILURES, Session
from app.utils.text import ascii_digits, compact_digits, numbers_in


def _tool(name: str, description: str, **properties) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(properties)}}}


_ACCOUNT_ID = {"type": "string", "description": "10-digit account number, ASCII digits only"}

TOOLS = [
    _tool("verify_customer", "Verify the customer. Call only with an account number and OTP the customer typed.",
          account_id=_ACCOUNT_ID, otp={"type": "string", "description": "6-digit OTP, ASCII digits only"}),
    _tool("get_account_balance", "Balance and account status (active or dormant) of the verified customer.",
          account_id=_ACCOUNT_ID),
    _tool("get_card_status", "Card last 4 digits and status of the verified customer.", account_id=_ACCOUNT_ID),
    _tool("request_card_block", "Step 1 of blocking a card: opens a confirmation request. Does not block anything.",
          account_id=_ACCOUNT_ID),
    _tool("block_card", "Step 2: block the card. Call only after the customer said yes to the confirmation question.",
          account_id=_ACCOUNT_ID, reason={"type": "string", "description": "e.g. lost, stolen"}),
    _tool("handoff_to_human", "Transfer the conversation to a human agent.",
          reason={"type": "string", "enum": MODEL_REASONS},
          summary={"type": "string", "description": "1-3 sentences in English for the human agent: what the customer "
                                                    "wants, key facts, what was already done. No OTPs."}),
]

BANK_FUNCTIONS = {"verify_customer", "get_account_balance", "get_card_status", "block_card"}


@dataclass
class ToolTrace:
    name: str
    account_id: str | None
    executed: bool
    result: dict


_YES = re.compile(
    r"\b(yes|yeah|yep|yup|confirm(ed)?|sure|go ahead|proceed|please do|do it|ok(ay)?|"
    r"ha+|hae|hya+|hyan|ji+|jee|kor[eo]n|korun|koro|kore den|kore din|block kor\w*)\b"
    r"|হ্যাঁ|হ্যা|হাঁ|জি|জ্বি|জ্বী|নিশ্চিত|করুন|করে দিন|করেন|ঠিক আছে", re.IGNORECASE)
_NO = re.compile(
    r"\b(no|not|nope|don'?t|do not|cancel|stop|wait|later|never|na+|nah|noy|lagbe na|thak|pore)\b"
    r"|(?<![\u0980-\u09FF])(না|নাহ|নয়|থাক|পরে|বাতিল)(?![\u0980-\u09FF])", re.IGNORECASE)


def is_confirmation(text: str) -> bool:
    text = text.replace("\u09af\u09bc", "\u09df")
    return bool(_YES.search(text)) and not _NO.search(text) and "?" not in text


class ToolGate:
    def __init__(self, bank: BankAPI, verification_ttl: float):
        self.bank = bank
        self.ttl = verification_ttl

    def run(self, session: Session, user_text: str, name: str, raw_arguments: str) -> ToolTrace:
        try:
            args = json.loads(raw_arguments or "{}")
        except json.JSONDecodeError:
            args = None
        handler = getattr(self, f"_{name}", None) if name in BANK_FUNCTIONS | {"request_card_block"} else None
        if handler is None or not isinstance(args, dict):
            return ToolTrace(name, None, False, {"error": "INVALID_CALL", "message": "Unknown tool or bad arguments."})

        account_id = compact_digits(str(args.get("account_id", ""))).strip()
        if name == "verify_customer":
            return self._verify_customer(session, user_text, account_id,
                                         compact_digits(str(args.get("otp", ""))).strip())
        if not session.verified_for(account_id, self.ttl):
            return ToolTrace(name, account_id, False, {
                "error": "NOT_VERIFIED",
                "message": "The customer is not verified for this account. Ask for their own 10-digit account number "
                           "and OTP. Share nothing about the account."})
        trace = handler(session, user_text, account_id, args)
        session.known_numbers |= numbers_in(json.dumps(trace.result))
        session.tools_used.add(name)
        return trace

    def _verify_customer(self, session: Session, user_text: str, account_id: str, otp: str) -> ToolTrace:
        def rejected(message: str) -> ToolTrace:
            return ToolTrace("verify_customer", account_id, False, {"error": "NOT_ATTEMPTED", "message": message})

        if not re.fullmatch(r"\d{10}", account_id) or not re.fullmatch(r"\d{6}", otp):
            return rejected("Need a 10-digit account number and a 6-digit OTP. Ask the customer for what is missing.")
        now = compact_digits(user_text)
        typed = " | ".join(compact_digits(text) for text in session.user_texts()) + " | " + now
        if account_id not in typed or otp not in typed:
            return rejected("The customer did not type these values. Ask for them; never guess.")
        if session.last_attempt_turn == session.turn or (account_id not in now and otp not in now):
            return rejected("Already tried. Ask the customer to send a new OTP.")

        session.last_attempt_turn = session.turn
        result = dict(self.bank.verify_customer(account_id, otp))
        session.checked_otp = otp
        if result["verified"]:
            session.verified_account, session.verified_at = account_id, time.monotonic()
            session.otp_failures = 0
            session.block_requested_turn = None
            session.tools_used.clear()
            session.known_numbers.clear()
        else:
            session.otp_failures += 1
            result["attempts_left"] = MAX_OTP_FAILURES - session.otp_failures
        return ToolTrace("verify_customer", account_id, True, result)

    def _get_account_balance(self, session, user_text, account_id, args) -> ToolTrace:
        result = self.bank.get_account_balance(account_id)
        session.balances.add(result["available_balance"])
        return ToolTrace("get_account_balance", account_id, True, result)

    def _get_card_status(self, session, user_text, account_id, args) -> ToolTrace:
        return ToolTrace("get_card_status", account_id, True, self.bank.get_card_status(account_id))

    def _request_card_block(self, session, user_text, account_id, args) -> ToolTrace:
        if self._block_confirmed(session, user_text):
            return ToolTrace("request_card_block", account_id, False, {
                "status": "CONFIRMED", "message": "The customer has just confirmed. Call block_card now."})
        card = self.bank.get_card_status(account_id)
        if card["status"] == "blocked":
            result = {"status": "ALREADY_BLOCKED", "card_last4": card["card_last4"]}
        else:
            session.block_requested_turn = session.turn
            result = {"status": "CONFIRMATION_REQUIRED", "card_last4": card["card_last4"],
                      "message": "Nothing is blocked yet. Ask the customer to confirm blocking this card (yes/no)."}
        return ToolTrace("request_card_block", account_id, False, result)

    @staticmethod
    def _block_confirmed(session: Session, user_text: str) -> bool:
        return session.block_requested_turn == session.turn - 1 and is_confirmation(user_text)

    def _block_card(self, session, user_text, account_id, args) -> ToolTrace:
        if not self._block_confirmed(session, user_text):
            trace = self._request_card_block(session, user_text, account_id, args)
            return ToolTrace("block_card", account_id, False, trace.result)
        session.block_requested_turn = None
        reason = ascii_digits(str(args.get("reason") or "customer request"))[:100]
        return ToolTrace("block_card", account_id, True, self.bank.block_card(account_id, reason))
