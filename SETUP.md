# Setup

Follow the steps from top to bottom.

## What you need

- Python 3.11 or newer. Check it with `python --version`.
- Two free API keys:
  - Gemini, for the main AI and the search: https://aistudio.google.com/apikey
  - Groq, for the backup AI: https://console.groq.com/keys

## 1. Open the project folder

Open a terminal in the folder that has `requirements.txt` in it.

## 2. Create a virtual environment

This keeps the project's packages separate from your other Python projects.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Mac or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

You should now see `(.venv)` at the start of the line in your terminal.

## 3. Install the packages

```bash
pip install -r requirements.txt
```

This needs about 550 MB of disk space and can take a few minutes, mostly because of the vector database.

## 4. Add your API keys

Make a copy of `.env.example` with the name `.env`:

```bash
cp .env.example .env
```

Open `.env` and fill in these two lines. Leave everything else as it is.

```text
LLM_API_KEY=your Gemini key
FALLBACK_LLM_API_KEY=your Groq key
```

Never share `.env` or upload it. Git already ignores it.

## 5. Start the agent

```bash
uvicorn app.api:app
```

It is ready when you see `Uvicorn running on http://127.0.0.1:8000`. Leave this terminal open. To stop the agent, press `Ctrl + C`.

## 6. Try it

Open http://127.0.0.1:8000 in your browser. You will see a chat page. Write a message and press Enter.

Try these two messages, one after the other:

1. `What is my balance? My account is 1234567890.` The agent asks for the OTP.
2. `482916` The agent says BDT 45,250.75. This is a test account, not a real one.

The small text under a reply shows its source, the bank tools that ran, and the time. `New chat` starts again from the beginning.

### Test the API with Swagger

Click `Swagger` at the top of the chat page, or open http://127.0.0.1:8000/docs.

1. Click `POST /chat`, then `Try it out`, then `Execute`. The box already has an example.
2. The reply has a `conversation_id`. The agent uses it to remember the chat. To continue the same chat, send it with your next message:

```json
{"message": "What is my balance? My account is 1234567890 and my OTP is 482916.", "conversation_id": "paste it here"}
```

For a new chat, leave `conversation_id` out. The chat page does all of this for you.

## 7. Run the tests (optional)

The tests need no internet and no API keys:

```bash
python -m pytest -q
```

You should see `118 passed`.

The evaluation uses the real AI and takes about 15 minutes with free keys:

```bash
python -m evals.run
```

## If something goes wrong

| Problem | What to do |
| :-- | :-- |
| `python` is not found | On Mac or Linux, use `python3`. On Windows, install Python from python.org and tick "Add python.exe to PATH" |
| Windows says that running scripts is disabled | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate the environment again |
| `No module named ...` | The environment is not active. Do step 2 again (only the second line), then step 3 |
| `LLM_API_KEY and LLM_MODEL are required` | The file `.env` is missing or the Gemini key is empty. Do step 4 again |
| `uvicorn` starts from a different folder, or a package is missing although you installed it | Run `python -m uvicorn app.api:app` instead. If that works, the `.venv` folder was copied or moved: delete it and do steps 2 and 3 again |
| The port is already in use | Run `uvicorn app.api:app --port 8001` and open http://127.0.0.1:8001 |
| `404` and "Unknown or expired conversation_id" | Remove the `conversation_id` line to start a new chat. Chats are also deleted when you restart the agent |
| The reply says "technical problem" | Both AIs failed. Check the two keys. If they are right, a free limit may be used up or Gemini may be slow, so try again later. A higher `LLM_TIMEOUT_SECONDS` in `.env` helps when Gemini is slow |
| `lancedb` doesn't install | It has no version for older Intel Macs. Use another computer |
