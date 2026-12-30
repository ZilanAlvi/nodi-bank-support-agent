from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from app.banking.bank import BankAPI
from app.banking.tools import TOOLS, ToolGate, ToolTrace
from app.config import Settings
from app.conversation.fraud import reports_request_for_secret
from app.conversation.handoff import (ALREADY_HANDED_OFF, CARD_BLOCKED, MESSAGES, MODEL_REASONS,
                                      NOT_AVAILABLE, Handoff, create_handoff)
from app.conversation.session import MAX_OTP_FAILURES, Session
from app.embedding.search import FAQSearch
from app.llm.gateway import LLMGateway, LLMReply, LLMUnavailable
from app.llm.guards import fact_problems, hide_identifiers, language_problems, promises_transfer
from app.llm.knowledge import cited_ids
from app.llm.prompts import system_prompt
from app.utils.logs import EventLog
from app.utils.text import Language, detect_language

MAX_MODEL_CALLS = 6
MAX_MESSAGE_CHARS = 2000


@dataclass
class TurnResult:
    reply: str = ""
    language: Language = "en"
    citations: list[str] = field(default_factory=list)
    faqs_found: list[str] = field(default_factory=list)
    handoff: Handoff | None = None
    tools: list[ToolTrace] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    fallback_used: bool = False
    guard_problems: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0

    def add_usage(self, reply: LLMReply) -> None:
        self.models.append(reply.model)
        self.fallback_used |= reply.fallback
        self.prompt_tokens += reply.prompt_tokens
        self.output_tokens += reply.output_tokens
        self.cost_usd += reply.cost


class Agent:
    def __init__(self, settings: Settings | None = None, bank: BankAPI | None = None,
                 llm: LLMGateway | None = None, log: EventLog | None = None, faq_search: FAQSearch | None = None):
        self.settings = settings or Settings()
        self.log = log or EventLog(self.settings.log_file)
        self.llm = llm or LLMGateway(self.settings, self.log)
        self.faq_search = faq_search or FAQSearch(self.settings, self.log)
        self.gate = ToolGate(bank or BankAPI(), self.settings.verification_ttl)

    def handle(self, session: Session, message: str) -> TurnResult:
        with session.lock:
            started = time.perf_counter()
            text = message.strip()[:MAX_MESSAGE_CHARS]
            session.turn += 1
            session.expire_verification(self.settings.verification_ttl)
            result = TurnResult(language=detect_language(text, session.language))
            session.language = result.language
            self._log(session, "user_message", language=result.language, text=text)

            if session.handoff:
                result.reply, result.handoff = ALREADY_HANDED_OFF[result.language], session.handoff
            else:
                try:
                    self._run_model(session, text, result)
                except LLMUnavailable:
                    self._hand_off(session, result, "technical_issue",
                                   f"Both AI models were unavailable. Last customer message: {text}")
                except Exception as exc:
                    self._log(session, "agent_error", error=type(exc).__name__, detail=str(exc)[:300])
                    self._hand_off(session, result, "technical_issue", "Unexpected error; the last action may not be "
                                   f"complete. Last customer message: {text}")
            result.reply = hide_identifiers(result.reply)
            result.citations = cited_ids(result.reply)
            session.remember("user", text)
            session.remember("assistant", result.reply)
            if session.checked_otp:
                session.forget_otp(session.checked_otp)
                session.checked_otp = None
            result.latency_ms = round((time.perf_counter() - started) * 1000)
            self._log(session, "agent_reply", text=result.reply, language=result.language,
                      faqs_found=result.faqs_found, citations=result.citations,
                      models=result.models, fallback_used=result.fallback_used,
                      guard_problems=result.guard_problems,
                      handoff=result.handoff.model_dump() if result.handoff else None,
                      prompt_tokens=result.prompt_tokens, output_tokens=result.output_tokens,
                      cost_usd=round(result.cost_usd, 6), latency_ms=result.latency_ms)
            return result

    def _log(self, session: Session, event: str, **fields) -> None:
        self.log.write(event, balances=session.balances, conversation_id=session.id, turn=session.turn, **fields)

    def _run_model(self, session: Session, text: str, result: TurnResult) -> None:
        if reports_request_for_secret(text):
            return self._hand_off(session, result, "suspected_fraud",
                                  "The customer reports that someone asked for their OTP, PIN or password. "
                                  f"Conversation: {self._recent(session, text)}")
        previous = session.user_texts()[-1:]
        result.faqs_found = self.faq_search.find(text, *previous, conversation_id=session.id)
        messages = [{"role": "system", "content": ""}, *session.history, {"role": "user", "content": text}]
        rewritten = False
        for _ in range(MAX_MODEL_CALLS):
            messages[0]["content"] = system_prompt(session, result.language, result.faqs_found)
            reply = self.llm.chat(messages, TOOLS, force_fallback=result.fallback_used, conversation_id=session.id)
            result.add_usage(reply)

            if reply.tool_calls:
                messages.append(reply.message)
                for call in reply.tool_calls:
                    if call.name == "handoff_to_human":
                        return self._model_handoff(session, result, call.arguments, text)
                    trace = self.gate.run(session, text, call.name, call.arguments)
                    result.tools.append(trace)
                    self._log(session, "tool_call", tool=trace.name, account_id=trace.account_id,
                              executed=trace.executed, result=trace.result)
                    if session.otp_failures >= MAX_OTP_FAILURES:
                        return self._hand_off(session, result, "verification_failed",
                                              f"Customer failed OTP verification {MAX_OTP_FAILURES} times. "
                                              f"Conversation: {self._recent(session, text)}")
                    messages.append({"role": "tool", "tool_call_id": call.id,
                                     "content": json.dumps(trace.result, ensure_ascii=False)})
                continue

            false_facts = fact_problems(reply.content, session, text)
            problems = false_facts + language_problems(reply.content, result.language)
            if problems:
                result.guard_problems += problems
                self._log(session, "draft_rejected", text=reply.content, problems=problems,
                          language=result.language)
            if not problems or (rewritten and not false_facts):
                result.reply = reply.content
                return None
            if rewritten:
                if promises_transfer(reply.content):
                    break
                result.reply = self._safe_reply(result)
                return None
            rewritten = True
            messages += [reply.message, {"role": "user", "content":
                         "[Automatic check, not the customer] Your draft was not sent. " + " ".join(problems) +
                         " Call a tool if you need one. Then write the corrected reply to the customer, without mentioning this check."}]
        self._hand_off(session, result, "low_confidence",
                       f"The assistant could not finish this request: {self._recent(session, text)}")

    @staticmethod
    def _card_blocked_text(result: TurnResult) -> str | None:
        for trace in result.tools:
            if trace.name == "block_card" and trace.executed and trace.result.get("success"):
                return CARD_BLOCKED[result.language].format(reference=trace.result["reference"])
        return None

    def _safe_reply(self, result: TurnResult) -> str:
        return self._card_blocked_text(result) or NOT_AVAILABLE[result.language]

    def _model_handoff(self, session: Session, result: TurnResult, raw_arguments: str, text: str) -> None:
        try:
            args = json.loads(raw_arguments)
        except json.JSONDecodeError:
            args = {}
        if not isinstance(args, dict):
            args = {}
        reason = args.get("reason") if args.get("reason") in MODEL_REASONS else "low_confidence"
        self._hand_off(session, result, reason, str(args.get("summary") or self._recent(session, text)))

    def _hand_off(self, session: Session, result: TurnResult, reason, summary: str) -> None:
        blocked = self._card_blocked_text(result)
        if blocked:
            summary = f"The card was blocked in this turn. {summary}"
        session.handoff = result.handoff = create_handoff(
            session.id, reason, result.language, summary, verified=session.verified_account is not None)
        message = MESSAGES[reason][result.language]
        result.reply = f"{blocked} {message}" if blocked else message

    @staticmethod
    def _recent(session: Session, text: str) -> str:
        return " / ".join([*session.user_texts()[-3:], text])
