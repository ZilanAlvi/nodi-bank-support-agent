from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from openai import APIConnectionError, APIStatusError, OpenAI

from app.config import Settings, cost_usd
from app.utils.logs import EventLog


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class LLMReply:
    content: str
    tool_calls: list[ToolCall]
    message: dict
    model: str
    fallback: bool
    prompt_tokens: int = 0
    output_tokens: int = 0

    @property
    def cost(self) -> float:
        return cost_usd(self.model, self.prompt_tokens, self.output_tokens)


@dataclass
class Provider:
    model: str
    client: object
    is_fallback: bool = False
    down_until: float = field(default=0.0)


def _is_outage(exc: Exception) -> bool:
    if isinstance(exc, APIStatusError):
        return exc.status_code == 429 or exc.status_code >= 500
    return isinstance(exc, (APIConnectionError, TimeoutError, ConnectionError))


def _portable(messages: list[dict]) -> list[dict]:
    clean = []
    for message in messages:
        if message.get("tool_calls"):
            calls = [{k: call[k] for k in ("id", "type", "function")} for call in message["tool_calls"]]
            message = {**message, "tool_calls": calls}
        clean.append(message)
    return clean


def _tools_as_text(messages: list[dict]) -> list[dict]:
    names = {call["id"]: call["function"]["name"] for m in messages for call in m.get("tool_calls") or []}
    clean = []
    for message in messages:
        if message.get("tool_calls"):
            continue
        if message["role"] == "tool":
            message = {"role": "user", "content": f"[Tool result from the system, not the customer] "
                                                  f"{names.get(message['tool_call_id'])}: {message['content']}"}
        clean.append(message)
    return clean


class LLMGateway:
    def __init__(self, settings: Settings, log: EventLog, primary=None, fallback=None):
        self.log = log
        self.cooldown = settings.primary_cooldown
        self._lock = threading.Lock()
        if primary is None:
            if not (settings.llm_api_key and settings.llm_model):
                raise RuntimeError("LLM_API_KEY and LLM_MODEL are required. Copy .env.example to .env.")
            primary = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url or None,
                             timeout=settings.llm_timeout, max_retries=0)
        if fallback is None and settings.fallback_api_key and settings.fallback_model:
            fallback = OpenAI(api_key=settings.fallback_api_key, base_url=settings.fallback_base_url or None,
                              timeout=settings.fallback_timeout, max_retries=1)
        self.primary = Provider(settings.llm_model, primary)
        self.fallback = Provider(settings.fallback_model, fallback, is_fallback=True) if fallback else None

    def chat(self, messages: list[dict], tools: list[dict], *, force_fallback: bool = False,
             conversation_id: str = "") -> LLMReply:
        cooling_down = time.monotonic() < self.primary.down_until
        order = [self.primary, self.fallback]
        if self.fallback is None:
            order = [self.primary]
        elif force_fallback or cooling_down:
            order = [self.fallback, self.primary]

        errors = []
        for position, provider in enumerate(order):
            if provider.is_fallback:
                to_send = _portable(messages)
            else:
                to_send = messages if position == 0 else _tools_as_text(messages)
            try:
                return self._call(provider, to_send, tools)
            except Exception as exc:
                errors.append(f"{provider.model}: {type(exc).__name__}")
                if provider is self.primary and _is_outage(exc):
                    with self._lock:
                        self.primary.down_until = time.monotonic() + self.cooldown
                switching_to = order[position + 1].model if position + 1 < len(order) else None
                self.log.write("llm_fallback" if switching_to else "llm_error", conversation_id=conversation_id,
                               failed_model=provider.model, error=type(exc).__name__, detail=str(exc)[:300],
                               switching_to=switching_to)
        raise LLMUnavailable("; ".join(errors))

    @staticmethod
    def _call(provider: Provider, messages: list[dict], tools: list[dict]) -> LLMReply:
        response = provider.client.chat.completions.create(
            model=provider.model, messages=messages, tools=tools, temperature=0)
        if not response.choices:
            raise ValueError("the model returned no choices")
        message = response.choices[0].message
        content = (message.content or "").strip()
        raw_calls = message.tool_calls or []
        if not content and not raw_calls:
            raise ValueError("the model returned an empty message")

        history: dict = {"role": "assistant", "content": content or None}
        if raw_calls:
            history["tool_calls"] = [call.model_dump(exclude_none=True) for call in raw_calls]
        usage = response.usage
        prompt = usage.prompt_tokens if usage else 0
        output = max(usage.total_tokens - prompt, usage.completion_tokens) if usage else 0
        return LLMReply(content, [ToolCall(c.id, c.function.name, c.function.arguments) for c in raw_calls],
                        history, provider.model, provider.is_fallback, prompt, output)
