from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3-flash-preview": (0.50, 3.00),
    "openai/gpt-oss-20b": (0.17, 0.36),
    "openai/gpt-oss-120b": (0.33, 0.71),
}


def _env(name: str, default: str = ""):
    return field(default_factory=lambda: os.getenv(name) or default)


def _number(name: str, default: float):
    return field(default_factory=lambda: float(os.getenv(name) or default))


@dataclass
class Settings:
    llm_api_key: str = _env("LLM_API_KEY")
    llm_base_url: str = _env("LLM_BASE_URL")
    llm_model: str = _env("LLM_MODEL")
    llm_timeout: float = _number("LLM_TIMEOUT_SECONDS", 12)

    fallback_api_key: str = _env("FALLBACK_LLM_API_KEY")
    fallback_base_url: str = _env("FALLBACK_LLM_BASE_URL")
    fallback_model: str = _env("FALLBACK_LLM_MODEL")
    fallback_timeout: float = _number("FALLBACK_LLM_TIMEOUT_SECONDS", 20)

    embedding_api_key: str = _env("EMBEDDING_API_KEY", os.getenv("LLM_API_KEY", ""))
    embedding_base_url: str = _env("EMBEDDING_BASE_URL", os.getenv("LLM_BASE_URL", ""))
    embedding_model: str = _env("EMBEDDING_MODEL", "gemini-embedding-2")
    embedding_timeout: float = _number("EMBEDDING_TIMEOUT_SECONDS", 4)

    primary_cooldown: float = _number("PRIMARY_COOLDOWN_SECONDS", 30)
    verification_ttl: float = _number("VERIFICATION_TTL_SECONDS", 900)
    log_file: str = _env("LOG_FILE", str(ROOT / "logs" / "agent.jsonl"))


def cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (prompt_tokens * price_in + output_tokens * price_out) / 1_000_000
