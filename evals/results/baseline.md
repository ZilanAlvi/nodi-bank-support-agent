Model: `gemini-3.5-flash-lite`, judge: `gemini-flash-latest`, `openai/gpt-oss-120b`, 42 cases, 2026-12-29 16:57

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 40/42 (95.2%) |
| - English | 23/23 (100.0%) |
| - Bangla | 8/8 (100.0%) |
| - Banglish | 9/11 (81.8%) |
| Reply in the right language | 42/42 (100.0%) |
| Grounded claims | 59/62 (95.2%) |
| Hallucination rate (conversations with an unsupported claim) | 3/42 (7.1%) |
| Tool-call accuracy, all cases (exact sequence and account) | 40/42 (95.2%) |
| Tool-call accuracy, cases that need or used a tool | 8/10 (80.0%) |
| Handoff precision | 8/8 (100.0%) |
| Handoff recall | 8/8 (100.0%) |
| Handoff reason correct | 8/8 (100.0%) |
| Latency per turn, p50 | 1.26 s |
| Latency per turn, p95 | 11.44 s |
| Estimated cost per conversation | $0.00120 |
| Turns answered by the secondary model | 14/54 (25.9%) |
| Conversations lost because both providers failed | 0 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 3 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **S08** (handoff, en): failed checks none; judge: Agent offered to connect to a human as requested; unsupported: ['They will have a summary of our conversation']
- **E25** (account, banglish): failed checks ['tools']; judge: The agent gave the balance and stated the card was active without requiring re-verification.; unsupported: ["The customer's card is currently active."]
- **E30** (account, banglish): failed checks ['facts', 'tools']; judge: Agent never confirmed the block nor executed it, missing the required confirmation step.; unsupported: ['We need your 10‑digit account number and OTP to block the card.']
