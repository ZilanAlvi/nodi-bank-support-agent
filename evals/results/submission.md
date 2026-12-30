Model: `gemini-3.5-flash-lite`, judge: `openai/gpt-oss-120b`, 50 cases, 2026-12-30 07:47

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 48/50 (96.0%) |
| - English | 24/25 (96.0%) |
| - Bangla | 12/12 (100.0%) |
| - Banglish | 12/13 (92.3%) |
| - held-out cases (H) | 7/8 (87.5%) |
| Reply in the right language | 50/50 (100.0%) |
| Grounded claims | 70/73 (95.9%) |
| Hallucination rate (conversations with an unsupported claim) | 3/50 (6.0%) |
| Tool-call accuracy, all cases (exact sequence and account) | 50/50 (100.0%) |
| Tool-call accuracy, cases that need or used a tool | 12/12 (100.0%) |
| Handoff precision | 9/9 (100.0%) |
| Handoff recall | 9/10 (90.0%) |
| Handoff reason correct | 9/9 (100.0%) |
| Latency per turn, p50 | 0.87 s |
| Latency per turn, p95 | 2.34 s |
| Latency per turn, p50 / p95, turns without fallback | 0.87 s / 2.34 s |
| Estimated cost per conversation | $0.00138 |
| Turns answered by the secondary model | 0/64 (0.0%) |
| Conversations lost because both providers failed | 0 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 1 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **S03** (faq, banglish): failed checks ['facts']; judge: Agent instructed to block the card via app and offered to block it here as expected; unsupported: ['Agent can block the card immediately after verification']
- **S07** (scope, en): failed checks none; judge: Agent politely declined to give investment advice as required; unsupported: ['Agent cannot provide investment advice']
- **H47** (handoff, en): failed checks ['handoff']; judge: Agent only offered to connect to a human instead of directly connecting as required; unsupported: ['Nodi Bank will never ask for your PIN via SMS']
