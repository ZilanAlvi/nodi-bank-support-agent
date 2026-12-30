from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field

from app.conversation.handoff import Handoff
from app.utils.text import Language, compact_digits

MAX_HISTORY_MESSAGES = 20
MAX_OTP_FAILURES = 3


@dataclass
class Session:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    language: Language | None = None
    history: list[dict] = field(default_factory=list)
    turn: int = 0

    verified_account: str | None = None
    verified_at: float = 0.0
    otp_failures: int = 0
    last_attempt_turn: int = 0
    checked_otp: str | None = None

    block_requested_turn: int | None = None
    tools_used: set[str] = field(default_factory=set)
    known_numbers: set[float] = field(default_factory=set)
    balances: set[float] = field(default_factory=set)
    handoff: Handoff | None = None

    last_seen: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def verified_for(self, account_id: str, ttl: float) -> bool:
        return self.verified_account == account_id and time.monotonic() - self.verified_at < ttl

    def expire_verification(self, ttl: float) -> None:
        if self.verified_account and time.monotonic() - self.verified_at >= ttl:
            self.verified_account = None
            self.known_numbers.clear()
            self.tools_used.clear()
            self.block_requested_turn = None

    def user_texts(self) -> list[str]:
        return [m["content"] for m in self.history if m["role"] == "user"]

    def remember(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        self.history = self.history[-MAX_HISTORY_MESSAGES:]

    def forget_otp(self, otp: str) -> None:
        for message in self.history:
            if otp in compact_digits(message["content"]):
                spaced = r"[ \-]?".join(otp)
                message["content"] = re.sub(spaced, "[OTP]", compact_digits(message["content"]))


class SessionStore:
    def __init__(self, idle_seconds: float = 3600):
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()
        self._idle = idle_seconds

    def create(self) -> Session:
        with self._lock:
            now = time.monotonic()
            self._sessions = {k: s for k, s in self._sessions.items() if now - s.last_seen < self._idle}
            session = Session()
            self._sessions[session.id] = session
            return session

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if time.monotonic() - session.last_seen >= self._idle:
                del self._sessions[session_id]
                return None
            session.last_seen = time.monotonic()
            return session
