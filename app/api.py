from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from app.agent import MAX_MESSAGE_CHARS, Agent
from app.config import ROOT
from app.conversation.handoff import Handoff
from app.conversation.session import SessionStore
from app.utils.text import Language

FRONTEND = ROOT / "frontend"

app = FastAPI(title="Nodi Bank support agent")
app.mount("/frontend", StaticFiles(directory=FRONTEND), name="frontend")
sessions = SessionStore()


@lru_cache(maxsize=1)
def get_agent() -> Agent:
    return Agent()


class ChatRequest(BaseModel):
    model_config = {"json_schema_extra": {"examples": [{"message": "What is the savings interest rate?"}]}}

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS)]
    conversation_id: str | None = Field(None, description="Leave out to start a new conversation")


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    language: Language
    citations: list[str]
    tools_executed: list[str]
    handoff: Handoff | None
    fallback_used: bool
    latency_ms: int


@app.post("/chat")
def chat(request: ChatRequest) -> ChatResponse:
    session = sessions.get(request.conversation_id) if request.conversation_id else sessions.create()
    if session is None:
        raise HTTPException(404, "Unknown or expired conversation_id. Leave it out to start a new conversation.")
    result = get_agent().handle(session, request.message)
    return ChatResponse(conversation_id=session.id, reply=result.reply, language=result.language,
                        citations=result.citations, handoff=result.handoff,
                        tools_executed=[t.name for t in result.tools if t.executed],
                        fallback_used=result.fallback_used, latency_ms=result.latency_ms)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
