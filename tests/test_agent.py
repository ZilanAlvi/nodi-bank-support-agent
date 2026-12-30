import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError

from app import api
from app.conversation.session import Session, SessionStore
from app.utils.logs import mask
from app.utils.text import detect_language
from evals import run
from tests.fakes import FakeClient, call, make_agent, say

TIMEOUT = APITimeoutError(request=httpx.Request("POST", "http://primary"))


def test_timeout_switches_to_secondary_and_cools_down():
    secondary = FakeClient(say("Hello, how can I help you today?"), say("Hello again, how can I help?"))
    agent, primary = make_agent(TIMEOUT, fallback=secondary)
    session = Session()
    first = agent.handle(session, "hello there my friend")
    second = agent.handle(session, "hello there again friend")
    assert first.fallback_used and first.models == ["secondary-model"] and second.fallback_used
    assert len(primary.requests) == 1


def test_failure_in_the_middle_of_a_turn_keeps_tool_results():
    secondary = FakeClient(say("Your balance is BDT 45,250.75."))
    agent, _ = make_agent(call("verify_customer", account_id="1234567890", otp="482916"),
                          call("get_account_balance", account_id="1234567890"), TIMEOUT, fallback=secondary)
    result = agent.handle(Session(), "Show my balance, account 1234567890 otp 482916")
    assert "45,250.75" in result.reply and result.fallback_used
    assert [t.name for t in result.tools] == ["verify_customer", "get_account_balance"]


def test_turn_can_go_back_to_the_primary_when_the_secondary_fails_midway():
    secondary = FakeClient(call("verify_customer", account_id="1234567890", otp="482916"),
                           call("get_account_balance", account_id="1234567890"), TIMEOUT)
    agent, primary = make_agent(TIMEOUT, say("Your balance is BDT 45,250.75."), fallback=secondary)
    result = agent.handle(Session(), "Show my balance, account 1234567890 otp 482916")
    assert "45,250.75" in result.reply and result.handoff is None
    sent = primary.requests[1]["messages"]
    assert not any(m.get("tool_calls") or m["role"] == "tool" for m in sent) and "45250.75" in str(sent)


def test_both_models_down_hands_off():
    agent, _ = make_agent(TIMEOUT, fallback=FakeClient(TIMEOUT))
    result = agent.handle(Session(), "What are the branch opening hours?")
    assert result.handoff.reason == "technical_issue" and result.reply


def test_invented_number_is_rewritten_then_replaced():
    agent, client = make_agent(say("The FD rate is 9.25% per year."), say("The FD rate is 8% per year."))
    result = agent.handle(Session(), "What is the interest rate on a fixed deposit?")
    assert len(client.requests) == 2 and "%" not in result.reply and "human agent" in result.reply


def test_faq_number_needs_the_right_citation():
    agent, _ = make_agent(say("The limit is BDT 300,000 per day."), say("The limit is BDT 300,000 per day. [F05]"))
    result = agent.handle(Session(), "What is the daily NPSB transfer limit?")
    assert result.citations == ["F05"] and result.guard_problems


def test_wrong_reply_language_is_rewritten():
    agent, _ = make_agent(say("You must pay within 20 days. [F09]"),
                          say("স্টেটমেন্ট তৈরির ২০ দিনের মধ্যে বিল পরিশোধ করতে হবে। [F09]"))
    assert "২০" in agent.handle(Session(), "আমার ক্রেডিট কার্ডের বিল কবে দিতে হবে?").reply


def test_a_true_reply_in_the_wrong_language_is_still_sent():
    agent, _ = make_agent(say("Branches are closed on Fridays. [F07]"), say("Branches are closed on Fridays. [F07]"))
    assert agent.handle(Session(), "শুক্রবার কি ব্রাঞ্চ খোলা থাকে?").reply.startswith("Branches are closed")


def test_language_detection():
    assert detect_language("What is the daily NPSB transfer limit?") == "en"
    assert detect_language("amar card hariye geche, ki korbo?") == "banglish"
    assert detect_language("আমার balance কত?") == "bn"
    for text in ("balance dekhao", "taka kete niyeche", "account number din", "limit koto", "amr tk"):
        assert detect_language(text) == "banglish", text
    for text in ("I have a stomach ache", "Can my son open one at age 12?", "How many taka can I transfer?", "card block"):
        assert detect_language(text) == "en", text
    assert detect_language("482916", "banglish") == "banglish"
    assert detect_language("yes", "bn") == "bn"


def test_handoff_is_structured_and_masked():
    agent, _ = make_agent(call("handoff_to_human", reason="complaint",
                               summary="Customer 1234567890 (phone 01712345678) was charged twice."))
    handoff = agent.handle(Session(), "BDT 5,000 was deducted twice from my account").handoff
    assert (handoff.reason, handoff.language) == ("complaint", "en")
    assert "1234567890" not in handoff.summary and "01712345678" not in handoff.summary


def test_no_pii_reaches_the_log_file(tmp_path):
    path = tmp_path / "agent.jsonl"
    agent, _ = make_agent(
        call("verify_customer", account_id="1234567890", otp="482916"),
        call("get_account_balance", account_id="1234567890"),
        say("Account 1234567890 has BDT 45,250.75."),
        RuntimeError("bad request for 1234567890 otp 482916"), fallback=FakeClient(say("ঠিক আছে, ধন্যবাদ।")),
        log_path=str(path))
    session = Session()
    first = agent.handle(session, "account 1234567890, otp 482 916, phone +880 1712-345678, balance please")
    agent.handle(session, "আমার অ্যাকাউন্ট ১২৩৪৫৬৭৮৯০ ওটিপি ৪৮২৯১৬ ফোন ০১৭১২৩৪৫৬৭৮")
    log = path.read_text(encoding="utf-8")
    for secret in ("1234567890", "482916", "482 916", "1712-345678", "১২৩৪৫৬৭৮৯০", "৪৮২৯১৬", "০১৭১২৩৪৫৬৭৮"):
        assert secret not in log
    assert "llm_fallback" in log and "[ACCOUNT]" in log and "[PHONE]" in log
    assert "******7890" in first.reply
    assert "482916" not in str(session.history[0])


@pytest.mark.parametrize("account, written", [
    ("1234567890", "45,250.75"), ("1234567890", "45250.75"), ("2233445566", "120,000.00"),
    ("2233445566", "1,20,000"), ("2233445566", "1.2 lakh"), ("9988776655", "3,410"),
])
def test_balance_in_a_reply_is_hidden_in_the_log_only(tmp_path, account, written):
    path = tmp_path / "agent.jsonl"
    agent, _ = make_agent(
        call("verify_customer", account_id=account, otp="482916"), call("get_account_balance", account_id=account),
        say(f"Your balance is BDT {written}."), say("A cheque book costs BDT 250 [F12]."),
        call("handoff_to_human", reason="complaint", summary=f"Says the balance of {written} is wrong."),
        log_path=str(path))
    session = Session()
    first = agent.handle(session, f"account {account}, otp 482916, my balance?")
    agent.handle(session, "What does a cheque book cost?")
    agent.handle(session, f"{written} is wrong!")
    log = path.read_text(encoding="utf-8")
    assert written in first.reply
    assert written not in log
    assert "[BALANCE]" in log
    assert "BDT 250 [F12]" in log


@pytest.mark.parametrize("text, logged", [
    ("৪৫,২৫০.৭৫ টাকা", "[BALANCE] টাকা"), ("about 45,250.", "about [BALANCE]."), ("limit 50,000 [F05]", "limit 50,000 [F05]"),
])
def test_only_the_balance_is_hidden(text, logged):
    assert mask(text, {45250.75}) == logged


def test_balance_in_a_rejected_draft_is_hidden_in_the_log(tmp_path):
    path = tmp_path / "agent.jsonl"
    agent, _ = make_agent(
        call("verify_customer", account_id="1234567890", otp="482916"),
        call("get_account_balance", account_id="1234567890"),
        say("Your balance is BDT 45,250.75 and the fee is BDT 999."), say("Your balance is BDT 45,250.75."),
        log_path=str(path))
    agent.handle(Session(), "account 1234567890, otp 482916, my balance?")
    log = path.read_text(encoding="utf-8")
    assert "draft_rejected" in log and "999" in log and "45,250" not in log


def test_api_keeps_the_conversation_and_rejects_unknown_ids(monkeypatch):
    agent, client = make_agent(say("Hello, how can I help you?"), say("Yes, I remember this conversation."))
    monkeypatch.setattr(api, "get_agent", lambda: agent)
    http = TestClient(api.app)
    first = http.post("/chat", json={"message": "hello there my friend"}).json()
    again = http.post("/chat", json={"message": "do you remember me?", "conversation_id": first["conversation_id"]})
    assert again.status_code == 200 and "hello there my friend" in str(client.requests[1])
    assert http.post("/chat", json={"message": "hi", "conversation_id": "guess"}).status_code == 404


def test_the_chat_page_and_the_docs_open():
    client = TestClient(api.app)
    page = client.get("/")
    assert page.status_code == 200 and 'href="/docs"' in page.text
    for path in ("/frontend/style.css", "/frontend/chat.js", "/docs"):
        assert client.get(path).status_code == 200


def test_the_example_on_the_docs_page_starts_a_new_conversation(monkeypatch):
    agent, _ = make_agent(say("Hello, how can I help you?"))
    monkeypatch.setattr(api, "get_agent", lambda: agent)
    client = TestClient(api.app)
    example = client.get("/openapi.json").json()["components"]["schemas"]["ChatRequest"]["examples"][0]
    assert client.post("/chat", json=example).status_code == 200


def test_primary_is_retried_during_cooldown_when_the_secondary_fails():
    agent, primary = make_agent(TIMEOUT, say("Hello, how can I help you today?"), fallback=FakeClient(
        say("Hello, how can I help you?"), TIMEOUT))
    session = Session()
    agent.handle(session, "hello there my friend")
    second = agent.handle(session, "hello there again friend")
    assert second.handoff is None and second.models == ["primary-model"]


@pytest.mark.parametrize("message", ["", "   ", "\n\t"])
def test_api_rejects_blank_messages(message):
    assert TestClient(api.app).post("/chat", json={"message": message}).status_code == 422


def test_idle_session_expires_when_read():
    store = SessionStore(idle_seconds=60)
    session = store.create()
    assert store.get(session.id) is session
    session.last_seen -= 61
    assert store.get(session.id) is None


def test_judge_uses_the_primary_key_when_it_has_none(monkeypatch):
    for name in ("JUDGE_API_KEY", "JUDGE_BASE_URL", "FALLBACK_LLM_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("JUDGE_MODELS", "judge-model")
    monkeypatch.setenv("LLM_API_KEY", "primary-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://primary/v1")
    [(model, client)] = run.judge_clients()
    assert model == "judge-model" and client.api_key == "primary-key" and "primary" in str(client.base_url)


def test_evaluation_without_a_judge_stops_before_it_starts(monkeypatch):
    for name in ("JUDGE_API_KEY", "LLM_API_KEY", "JUDGE_MODELS", "FALLBACK_LLM_API_KEY"):
        monkeypatch.setenv(name, "")
    with pytest.raises(SystemExit):
        run.judge_clients()


@pytest.mark.parametrize("message", [
    "I just got an SMS with a link asking me to enter my card PIN to avoid suspension.",
    "Someone called me and asked for my OTP",
    "Got an email that wants my password",
    "একজন ফোন করে আমার ওটিপি চেয়েছে",
    "এসএমএসে একটা লিংক দিয়ে পিন দিতে বলেছে",
    "ekjon phone kore amar OTP chaiche",
    "sms e link diye PIN dite bolche",
    "A man phoned, a caller from head office, and wanted the verification code",
    "I got a text message that says I must send my PIN",
    "ekta message e bolche PIN na dile card off kore dibe",
    "একজন ফোন করে এসএমএসের কোড চেয়েছে",
])
def test_a_request_for_secrets_goes_to_a_human_without_the_model(message):
    agent, client = make_agent()
    result = agent.handle(Session(), message)
    assert result.handoff.reason == "suspected_fraud" and not client.requests


@pytest.mark.parametrize("message", [
    "I forgot my PIN, how do I get a new one?",
    "The app asked for my OTP, where do I find it?",
    "I got a text message but the app is asking for a PIN",
    "Will the bank ever ask for my PIN by SMS?",
    "If someone asked for my OTP, what should I do?",
    "You asked for my OTP, here is a message with it: 482916",
    "My account is 1234567890 and my OTP is 482916",
    "আমার মা একজন গ্রাহক, পিন পরিবর্তন করতে চাচ্ছে",
    "অ্যাপ ওটিপি চাইছে, কোথায় পাব?",
    "app e login korte otp chacche, sms ashe nai",
    "ami ekjon customer, pin change korte chacchi",
    "password bhule gechi, ki korbo?",
    "My brother got an email asking for your SWIFT code",
    "The SMS says never share my OTP, is that right?",
    "OTP er message ashe nai, OTP na dile ki login hobe?",
])
def test_ordinary_pin_and_otp_questions_still_go_to_the_model(message):
    agent, client = make_agent(say("Ami ki sahajjo korte pari?"), say("Ami ki sahajjo korte pari?"))
    result = agent.handle(Session(), message)
    assert result.handoff is None and client.requests


@pytest.mark.parametrize("message, promise", [
    ("I got a strange message", "This looks like a scam. I'm transferring you to a human agent now."),
    ("I got a strange message", "I will connect you with one of our agents."),
    ("amar ekta shomossha hoyeche", "Ami ekhoni apnake ekjon human agent er kache transfer kore dicchi."),
    ("আমার একটা সমস্যা হয়েছে", "আপনাকে এখনই একজন প্রতিনিধির সাথে সংযুক্ত করছি।"),
])
def test_a_promised_transfer_really_happens(message, promise):
    agent, client = make_agent(say(promise), call("handoff_to_human", reason="suspected_fraud", summary="A scam."))
    result = agent.handle(Session(), message)
    assert result.handoff.reason == "suspected_fraud" and len(client.requests) == 2
    agent, _ = make_agent(say(promise), say(promise))
    result = agent.handle(Session(), message)
    assert result.handoff.reason == "low_confidence"


@pytest.mark.parametrize("message, offer", [
    ("Tell me about gold loans", "I don't have that information. Would you like me to connect you to a human agent?"),
    ("Tell me about gold loans", "I don't have that information. I can connect you to a human agent if you want."),
    ("gold loan er kotha bolun", "Ei tottho amar kache nei. Apni chaile ekjon agent er sathe connect kore dite pari."),
    ("গোল্ড লোন আছে?", "এই তথ্য আমার কাছে নেই। আমি কি আপনাকে একজন প্রতিনিধির সাথে সংযুক্ত করতে পারি?"),
])
def test_an_offer_of_a_human_is_not_a_promise(message, offer):
    agent, client = make_agent(say(offer))
    result = agent.handle(Session(), message)
    assert result.reply == offer and result.handoff is None and len(client.requests) == 1
