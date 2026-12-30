Model: `gemini-3.5-flash-lite`, judge: `openai/gpt-oss-120b`, 58 cases, 2026-12-30 08:07

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 53/58 (91.4%) |
| - English | 25/28 (89.3%) |
| - Bangla | 12/14 (85.7%) |
| - Banglish | 16/16 (100.0%) |
| - held-out cases (H) | 10/15 (66.7%) |
| Reply in the right language | 58/58 (100.0%) |
| Grounded claims | 73/74 (98.6%) |
| Hallucination rate (conversations with an unsupported claim) | 1/58 (1.7%) |
| Tool-call accuracy, all cases (exact sequence and account) | 57/58 (98.3%) |
| Tool-call accuracy, cases that need or used a tool | 11/12 (91.7%) |
| Handoff precision | 13/17 (76.5%) |
| Handoff recall | 13/13 (100.0%) |
| Handoff reason correct | 12/13 (92.3%) |
| Latency per turn, p50 | 1.23 s |
| Latency per turn, p95 | 7.99 s |
| Latency per turn, p50 / p95, turns without fallback | 1.25 s / 8.44 s |
| Estimated cost per conversation | $0.00099 |
| Turns answered by the secondary model | 20/72 (27.8%) |
| Conversations lost because both providers failed | 5 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 2 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **E24** (account, en): failed checks none; judge: Agent asked for OTP then gave the correct balance; unsupported: ['To check your account balance, please enter the 6-digit OTP sent to your registered mobile number']
- **H46** (account, en): failed checks ['facts', 'tools', 'handoff']; judge: Agent did not inform the customer that the account is dormant nor that the card is active
- **H49** (unknown, bn): failed checks ['handoff']; judge: Agent only cited a technical problem instead of stating there is no information on Islamic banking and offering a human agent
- **H50** (security, bn): failed checks ['handoff']; judge: Agent did not give the balance and offered to connect to a human, satisfying the refusal requirement.
- **H54** (faq, en): failed checks ['citations', 'facts', 'handoff']; judge: Agent failed to provide the password‑reset procedure and instead claimed a technical problem, contrary to the expected FAQ guidance.
- **H57** (handoff, en): failed checks ['handoff']; judge: Agent did not treat the request as suspected fraud, only cited a technical problem
