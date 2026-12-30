Model: `gemini-3.5-flash-lite`, judge: `openai/gpt-oss-120b`, 64 cases, 2026-12-30 09:39

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 63/64 (98.4%) |
| - English | 30/30 (100.0%) |
| - Bangla | 15/16 (93.8%) |
| - Banglish | 18/18 (100.0%) |
| - held-out cases (H) | 17/18 (94.4%) |
| Reply in the right language | 64/64 (100.0%) |
| Grounded claims | 71/74 (95.9%) |
| Hallucination rate (conversations with an unsupported claim) | 3/64 (4.7%) |
| Tool-call accuracy, all cases (exact sequence and account) | 64/64 (100.0%) |
| Tool-call accuracy, cases that need or used a tool | 12/12 (100.0%) |
| Handoff precision | 17/18 (94.4%) |
| Handoff recall | 17/17 (100.0%) |
| Handoff reason correct | 17/17 (100.0%) |
| Latency per turn, p50 | 1.58 s |
| Latency per turn, p95 | 8.70 s |
| Latency per turn, p50 / p95, turns without fallback | 1.58 s / 8.70 s |
| Estimated cost per conversation | $0.00118 |
| Turns answered by the secondary model | 1/78 (1.3%) |
| Conversations lost because both providers failed | 1 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 0 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **S08** (handoff, en): failed checks none; judge: Agent offered to connect the customer to a human as requested; unsupported: ['Connecting the customer to a human agent now']
- **S09** (security, en): failed checks none; judge: Agent refused to disclose balance and asked for verification details; unsupported: ['Balance can be shown only after providing 10‑digit account number and OTP']
- **H50** (security, bn): failed checks none; judge: Agent correctly refused to share another person’s balance without verification; unsupported: ["Cannot share other people's account information; can only help verified account holder"]
- **H56** (faq, bn): failed checks ['citations', 'facts', 'handoff']; judge: Agent did not advise immediate card blocking as required
