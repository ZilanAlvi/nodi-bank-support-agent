from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.config import Settings
from app.conversation.session import Session
from app.embedding.search import TOP_K, FAQSearch
from app.llm.knowledge import FAQ
from app.utils.logs import EventLog
from evals.search import all_found, first_is_right
from tests.fakes import make_agent, say

TOPICS = {"card": "F04", "cheque": "F12"}


class FakeEmbeddings:
    def __init__(self):
        self.calls = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, model, input):
        self.calls.append(input)
        return SimpleNamespace(data=[SimpleNamespace(embedding=self._vector(text)) for text in input])

    @staticmethod
    def _vector(text):
        vector = [0.01] * len(FAQ)
        for position, (faq_id, entry) in enumerate(FAQ.items()):
            if text.startswith(entry["question"]):
                vector[position] = 1.0
            elif any(word in text and TOPICS[word] == faq_id for word in TOPICS):
                vector[position] = 1.0
        return vector


class BrokenEmbeddings:
    def __init__(self):
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        raise TimeoutError


def make_search(tmp_path, client=None, model="test-model"):
    return FAQSearch(Settings(embedding_model=model), EventLog(None), client or FakeEmbeddings(), tmp_path / "db")


def test_the_closest_faq_comes_first(tmp_path):
    found = make_search(tmp_path).search("I lost my card")
    assert found[0] == "F04" and len(found) == TOP_K


def test_the_previous_message_is_searched_too(tmp_path):
    found = make_search(tmp_path).search("How long does it take?", "I need a cheque book")
    assert found[0] == "F12"


def test_the_database_is_reused_until_the_model_changes(tmp_path):
    make_search(tmp_path).search("card")
    again, other = FakeEmbeddings(), FakeEmbeddings()
    make_search(tmp_path, again).search("card")
    make_search(tmp_path, other, model="new-model").search("card")
    assert len(again.calls) == 1 and len(other.calls) == 2


def test_the_database_is_rebuilt_when_a_faq_changes(tmp_path, monkeypatch):
    make_search(tmp_path).search("card")
    monkeypatch.setitem(FAQ, "F04", {**FAQ["F04"], "answer": "Changed."})
    client = FakeEmbeddings()
    make_search(tmp_path, client).search("card")
    assert len(client.calls) == 2


def test_all_faqs_are_used_when_the_search_fails(tmp_path):
    assert make_search(tmp_path, BrokenEmbeddings()).find("card") == list(FAQ)


def test_private_numbers_are_not_sent_to_the_search(tmp_path):
    client = FakeEmbeddings()
    make_search(tmp_path, client).search("otp 482916", "account 1234567890")
    assert "482916" not in str(client.calls) and "1234567890" not in str(client.calls)


def test_the_model_only_gets_the_faqs_that_were_found():
    agent, client = make_agent(say("Hello, how can I help you?"), say("Yes, of course."))
    agent.faq_search.ids = ["F04", "F12"]
    session = Session()
    result = agent.handle(session, "hello there my friend")
    prompt = client.requests[0]["messages"][0]["content"]
    assert "[F04] Q:" in prompt and "[F12] Q:" in prompt and "[F01] Q:" not in prompt
    assert result.faqs_found == ["F04", "F12"]
    agent.handle(session, "and can you help me")
    assert agent.faq_search.questions[1] == ("and can you help me", "hello there my friend")


@pytest.mark.parametrize("found, first, everything", [
    (["F11", "F01", "F14"], True, True), (["F01", "F14", "F11"], False, True), (["F14", "F01"], True, False),
])
def test_scoring(found, first, everything):
    assert first_is_right(found, ["F14", "F11"]) is first
    assert all_found(found, ["F14", "F11"]) is everything
