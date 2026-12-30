from __future__ import annotations

import json
from types import SimpleNamespace

from openai.types.chat import ChatCompletionMessage

from app.agent import Agent
from app.config import Settings
from app.llm.gateway import LLMGateway
from app.llm.knowledge import FAQ
from app.utils.logs import EventLog


def say(text: str) -> dict:
    return {"role": "assistant", "content": text}


def call(name: str, **args) -> dict:
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": f"c-{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


class FakeClient:
    def __init__(self, *script):
        self.script, self.requests = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return SimpleNamespace(choices=[SimpleNamespace(message=ChatCompletionMessage(**step))],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=10, total_tokens=110))


class FakeSearch:
    def __init__(self, *ids):
        self.ids, self.questions = list(ids or FAQ), []

    def find(self, message, previous=None, conversation_id=""):
        self.questions.append((message, previous))
        return self.ids


def make_agent(*script, fallback=None, log_path=None, **settings) -> tuple[Agent, FakeClient]:
    config = Settings(llm_model="primary-model", fallback_model="secondary-model", fallback_api_key="", **settings)
    log = EventLog(log_path)
    client = FakeClient(*script)
    return Agent(config, llm=LLMGateway(config, log, primary=client, fallback=fallback), log=log,
                 faq_search=FakeSearch()), client
