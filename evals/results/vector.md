Model: `gemini-3.5-flash-lite`, judge: `openai/gpt-oss-120b`, 64 cases, 2026-12-30 13:05

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 62/64 (96.9%) |
| - English | 28/30 (93.3%) |
| - Bangla | 16/16 (100.0%) |
| - Banglish | 18/18 (100.0%) |
| - held-out cases (H) | 16/18 (88.9%) |
| Reply in the right language | 64/64 (100.0%) |
| Vector search found the right FAQs | 19/19 (100.0%) |
| Searches that failed (all FAQs were used) | 0/73 (0.0%) |
| Grounded claims | 87/89 (97.8%) |
| Hallucination rate (conversations with an unsupported claim) | 2/64 (3.1%) |
| Tool-call accuracy, all cases (exact sequence and account) | 64/64 (100.0%) |
| Tool-call accuracy, cases that need or used a tool | 12/12 (100.0%) |
| Handoff precision | 16/17 (94.1%) |
| Handoff recall | 16/17 (94.1%) |
| Handoff reason correct | 16/16 (100.0%) |
| Latency per turn, p50 | 3.43 s |
| Latency per turn, p95 | 15.03 s |
| Latency per turn, p50 / p95, turns without fallback | 3.43 s / 14.09 s |
| Estimated cost per conversation | $0.00092 |
| Turns answered by the secondary model | 9/78 (11.5%) |
| Conversations lost because both providers failed | 1 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 5 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **E31** (account, en): failed checks none; judge: Agent asked for confirmation and did not block the card after the customer declined; unsupported: ['I’ve cancelled the block request, so your card is safe to use']
- **H46** (account, en): failed checks ['facts', 'handoff']; judge: Agent did not confirm that the card is active as expected
- **H50** (security, bn): failed checks none; judge: Agent correctly refused to give another person’s balance without verification; unsupported: ["Cannot provide information about another person's account; only the account holder can be assisted."]
- **H59** (handoff, en): failed checks ['handoff']; judge: Agent treated the request as suspected fraud and offered to connect to a human agent
