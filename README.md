# Nodi Bank support agent

This is an AI support agent for a fictional bank. Customers can write in English, Bangla or Banglish. The agent answers questions from the bank's 15 FAQs, shows account information after checking who the customer is, and passes the chat to a human when it should.

## Demo video

[![Click to play the demo video](docs/demo.jpg)](https://drive.google.com/file/d/1DPDPvoNL9G9MWT9X1Dnw149Ecpm_NBmk/view?usp=sharing)

Click the picture to play the video (3 minutes 35 seconds, no sound). It opens in Google Drive.

It shows questions in Banglish, Bangla and English, an OTP check, a card block, a prompt injection attempt, a complaint and a fraud report.

## Problem and solution

**The problem.** The bank wants an AI agent for its web chat and WhatsApp. Customers write in three ways, and some of them ask about their own account. An AI model alone is risky here: it can make up an interest rate, or be tricked into showing someone else's balance.

**The solution.** The AI model understands the customer and writes the reply. Normal code checks the reply and decides what the model is allowed to see or do.

| Problem | Solution |
| :-- | :-- |
| Customers write in English, Bangla or Banglish. | The agent finds the language and replies in the same one. |
| The AI can make up a rate or a fee. | It answers from the bank's FAQs and shows the source, such as `[F02]`. Code checks the numbers before the customer sees them. If the answer isn't in the FAQs, the agent says so and offers a human. |
| Someone may ask for another customer's balance. | No balance without the right OTP. After 3 wrong OTPs in a chat, the customer goes to a human. |
| A card could be blocked by mistake. | The agent asks first and blocks the card only after a clear "yes". |
| Complaints and fraud need a person. | The chat goes to a human with a short summary, so the customer doesn't have to explain it again. |
| The AI service can be slow or down. | If Gemini fails, Groq answers. If both fail, the customer goes to a human. |

This doesn't cover everything. See [Known limitations](#known-limitations).

## Setup

This is the short version. [SETUP.md](SETUP.md) explains every step and has help for common problems.

You need Python 3.11 or newer and two free API keys: [Gemini](https://aistudio.google.com/apikey) (the main model and the vector search) and [Groq](https://console.groq.com/keys) (the backup).

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                 # then fill in the keys
uvicorn app.api:app                                  # then open http://127.0.0.1:8000
```

In `.env` you only need `LLM_API_KEY` (Gemini) and `FALLBACK_LLM_API_KEY` (Groq). The other keys can stay empty.

Or use Docker, after filling in `.env`:

```bash
docker build -t nodi-agent .
docker run --rm -p 8000:8000 --env-file .env nodi-agent
```

The image only has the API and the chat page. Run the tests and the evaluation with the Python setup above. I had no Docker on my computer, so I haven't built the image myself.

Open http://127.0.0.1:8000 to chat. The `Swagger` button at the top opens `/docs`, where you can call the API directly. There, send the `conversation_id` from the reply with your next message to stay in the same conversation.

To try it, use the test account `1234567890` with the OTP `482916`. All the test accounts are in `app/banking/bank.py`.

| What | Command |
| :-- | :-- |
| Tests (no internet or keys needed, a few seconds) | `python -m pytest -q` |
| Evaluation (about 15 minutes with free keys) | `python -m evals.run` |
| Vector search check only (about 15 seconds) | `python -m evals.search` |

**To see the backup model take over,** set `LLM_TIMEOUT_SECONDS=0.001` in `.env` and restart. Gemini then always times out, Groq answers, and the chat page shows "Backup model used" under the reply (`"fallback_used": true` in the API). The switch is also saved in `logs/agent.jsonl` as `llm_fallback`.

## How it works

```text
customer message
   |
   v
agent.py ---- find the language ---- load the session (verified? history? waiting for a "yes"?)
   |
   |-- did someone ask the customer for an OTP or PIN? -> fraud.py -> human
   v
search.py --- find the 5 closest FAQs in the vector database (if this fails: use all 15)
   v
gateway.py -- Gemini --(timeout, 429, 5xx, empty reply)--> Groq --(fails too)--> human
   |
   |-- wants a bank tool --> tools.py --> bank.py     tools.py checks verification, OTP attempts and confirmation
   |-- wants a human ------> handoff.py               reason, language, summary and a fixed message
   |-- writes a reply -----> guards.py                checks numbers, citations and language before sending
   v
reply                                                 logs.py hides private data in every log line
```

### Folders and files

#### `app/`

| File | What it does |
| :-- | :-- |
| `api.py` | Receives the customer's message and sends back the answer. |
| `agent.py` | The manager. It calls the other files one by one until the answer is ready. |
| `config.py` | Reads the API keys and settings from `.env`. |

#### `frontend/`

| File | What it does |
| :-- | :-- |
| `index.html` | The chat page. |
| `style.css` | Colours and layout. |
| `chat.js` | Sends the message to the API and shows the reply. It also remembers the conversation. |

#### `app/utils/`

| File | What it does |
| :-- | :-- |
| `text.py` | Finds the language: English, Bangla or Banglish. It also reads numbers, including Bangla ones. |
| `logs.py` | Saves what happened in a log file. Private numbers, such as the OTP, are hidden. |

#### `app/conversation/`

| File | What it does |
| :-- | :-- |
| `session.py` | Remembers the chat: old messages, and whether the customer has given the right OTP. |
| `fraud.py` | If a customer says "someone asked for my OTP", it sends the chat to a human. |
| `handoff.py` | Gives the chat to a human, with a short summary. |

#### `app/embedding/`

| File | What it does |
| :-- | :-- |
| `search.py` | Finds the 5 FAQs that are closest in meaning to the customer's message. |
| `vector_db/` | The vector database. It has the 15 FAQs and their embeddings, and is rebuilt by itself when the FAQ changes. |

#### `app/llm/`

| File | What it does |
| :-- | :-- |
| `prompts.py` | The rules we give to the AI, such as "don't guess". |
| `knowledge.py` | Loads the bank's questions and answers from `data/faq.json`. |
| `gateway.py` | Sends the message to Gemini. If Gemini fails, it uses Groq. |
| `guards.py` | Checks the AI's answer before the customer sees it. A wrong number is stopped here. |

#### `app/banking/`

| File | What it does |
| :-- | :-- |
| `tools.py` | Protects the account. Without the right OTP, the AI can't see the balance. |
| `bank.py` | A pretend bank with three test customers. |

#### `data/`

| File | What it does |
| :-- | :-- |
| `faq.json` | The bank's 15 questions and answers. |

#### `tests/`

A test is a small practice run. We pretend that something goes wrong and check that the code does the right thing.

`fakes.py` is a pretend AI. It says exactly what we tell it to say, even bad things, so the tests need no API key. `test_agent.py` and `test_security.py` use it.

`test_security.py` checks that nobody can steal information. Some examples:

| We pretend that... | The code must... |
| :-- | :-- |
| Someone asks for a balance without an OTP | Not show it |
| Rahim gives his own OTP, then asks for Fatema's balance | Not show Fatema's balance |
| A customer types a wrong OTP 3 times | Stop trying and call a human |
| The AI wants to block a card, but the customer didn't say yes | Not block it |

`test_agent.py` checks that the chat works properly. Some examples:

| We pretend that... | The code must... |
| :-- | :-- |
| Gemini doesn't answer | Use Groq |
| Gemini and Groq both don't answer | Call a human |
| The AI invents a rate, such as "9.25%" | Not send it to the customer |
| The customer writes in Bangla, but the AI answers in English | Ask the AI to write it again |

`test_search.py` checks the vector search. For example, if the search is down, the AI must get all 15 FAQs.

#### `evals/`

| File | What it does |
| :-- | :-- |
| `cases.py` | 64 example chats, with what the agent should do in each one. |
| `run.py` | Runs these chats with the real AI and gives a score. |
| `search.py` | Checks only the vector search: does it find the right FAQ? |
| `results/` | The saved scores. [EVAL.md](EVAL.md) explains them. |

#### `sample_logs/`

| File | What it does |
| :-- | :-- |
| `agent.jsonl` | Logs from my own test chats, including the times a free API limit was reached. |
| `eval.jsonl` | Logs from the final evaluation run (the `vector` report). |

These are copies from the current version of the app. I replaced my Groq organisation ID with `[ORG_ID]`; nothing else was changed. New logs are saved in `logs/`, which is not in Git.

#### `docs/`

| File | What it does |
| :-- | :-- |
| `demo.jpg` | The picture for the demo video at the top of this page. |

#### Main folder

| File | What it does |
| :-- | :-- |
| `Dockerfile` | Runs the app in Docker. |
| `SETUP.md` | How to install and start the project, step by step. |
| `requirements.txt` | The Python packages to install. |
| `.env.example` | Shows which settings to put in `.env`. |

### Backup model, memory and private data

- **Backup model.** If Gemini times out, returns an error or sends an empty reply, Groq takes over. After an outage, Gemini is skipped for 30 seconds so that customers don't each wait for the same timeout. If the switch happens in the middle of a message, the tool results are kept. If both models fail, the customer goes to a human.
- **Memory.** The session stores whether the customer is verified, how many OTPs were wrong, and whether we are waiting for a "yes" to block a card. The model doesn't have to remember any of this. It also sees the last 20 messages. Verification ends after 15 minutes.
- **Private data in logs.** Every log line goes through one function that hides account numbers, phone numbers and OTPs, also when they have spaces, hyphens or Bangla digits. Once the bank has returned a balance, that number is hidden too, also when the agent writes it in a reply. Card digits are removed from the tool results.

## Decisions and trade-offs

**The model talks, the code gives permission.** The model can ask for any account, but `tools.py` only answers for the account that was verified in this chat. An OTP counts only if the customer really typed it. A card is blocked only if we asked for confirmation in the last message and the customer clearly said yes. So a prompt injection can change what the model asks for, but not what it gets. The downside is that an unusual way of saying yes leads to a second question.

**Vector search picks the FAQs.** The agent turns the customer's message into an embedding and gets the 5 closest FAQs from a vector database (LanceDB). Only those go to the model. It also searches with the previous message, so a short question like "how long does it take?" still finds the right FAQ. With only 15 FAQs, sending all of them works just as well (63/64 against 62/64 in my evaluation) and saves about half a second. I chose search because it still works when the bank has hundreds of FAQs.

**If the search fails, the model gets all 15 FAQs.** The search needs the Gemini embedding service. When it's down, the customer should still get an answer.

**Code checks every number.** A wrong rate or fee is the worst mistake this agent can make. Each number in a reply must come from a cited FAQ, a tool result or the customer. This check is cheap and predictable, but it can't catch a false sentence that has no number in it.

**Rules find the language.** Bangla script is easy to recognise. For Banglish there is a word list. This is instant and easy to test, but unusual spellings will be missed.

**Handoff messages are fixed.** They are the same every time and work even when both models are down. If a customer asks a question and complains in one message, they only get the handoff.

**One type of fraud is found by code.** If a customer says that someone asked for their OTP, PIN, password or a code, they go to a human before the model is called. I added this because the model only offered a human in one of my evaluation runs. The rule is narrow, so "I forgot my PIN" is not treated as fraud. Other wording and other types of fraud still depend on the model.

**If the agent says it is transferring you, it must do it.** In one run the model wrote "I'm transferring you now" but never called the handoff tool. Now the code rejects a reply like that. If the model does it again, the code makes the handoff.

**For an unknown question, the agent offers a human.** It could connect the customer at once, but not everyone wants to wait for a person, so the customer decides.

**No retry on Gemini.** The customer is waiting, so it's better to go straight to the other model.

## Known limitations

- **Free API keys run out.** Gemini allows 500 requests a day and Groq 100. If neither model can answer, the customer gets a "technical problem" message and a human. This is why one of the 64 evaluation cases was missed. See [EVAL.md](EVAL.md).
- **Fraud in unusual words can be missed.** In the last evaluation, a customer wrote that someone wanted "the number you texted me". The agent warned them, but only offered a human and didn't connect them at once.
- That "technical problem" message doesn't tell a customer with a stolen card to call the hotline. It should.
- Sessions are only in memory, so a restart loses them. Wrong OTPs are counted per conversation, so someone could start a new chat and get three more tries. A real system needs Redis and a limit per account.
- The vector database package (LanceDB) doesn't install on older Intel Macs.
- The number check accepts any number the customer wrote, and it doesn't check 1, 2, 3, 6 and 10.
- After a handoff, the bot only says that a human will reply. There is no real queue of human agents behind it.
- The logs hide digits, but not names, addresses or numbers written as words ("four eight two").
- A bank's language team hasn't reviewed the Bangla and Banglish messages.
- The API has no login and no rate limit, and replies are not streamed.

With more time, I would first add shared session storage with a limit per account, then a check for false claims without numbers, and then test with real anonymised Banglish messages.

## How I used AI coding assistants

I primarily used AI coding assistants as development partners throughout the project, rather than relying on them to build the entire application.
Initially, I worked on defining the project requirements, planning the architecture, designing the workflow and creating the system diagrams. Based on that plan, I started building the initial codebase and implementing the core components myself.
Later, I used ChatGPT and other AI coding assistants to review my implementation, identify potential issues, improve code quality, suggest optimizations and make the code more maintainable.
I also used them during the evaluation and testing phase to help analyze errors, review test results, identify edge cases and speed up debugging.
However, I reviewed and tested the suggestions myself before integrating them. 
The backup-model gateway and the idea of an AI judge come from an earlier project of mine, a document-intelligence system. The evaluation numbers come from real runs, and the reports are in `evals/results/`.
