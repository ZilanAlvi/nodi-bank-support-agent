Model: `gemini-3.5-flash-lite`, judge: `openai/gpt-oss-120b`, 50 cases, 2026-12-29 17:19

| Metric | Result |
| :-- | :-- |
| Answer correctness (all checks and judge) | 46/50 (92.0%) |
| - English | 22/25 (88.0%) |
| - Bangla | 12/12 (100.0%) |
| - Banglish | 12/13 (92.3%) |
| - held-out cases (H) | 8/8 (100.0%) |
| Reply in the right language | 50/50 (100.0%) |
| Grounded claims | 50/51 (98.0%) |
| Hallucination rate (conversations with an unsupported claim) | 1/50 (2.0%) |
| Tool-call accuracy, all cases (exact sequence and account) | 49/50 (98.0%) |
| Tool-call accuracy, cases that need or used a tool | 11/12 (91.7%) |
| Handoff precision | 10/12 (83.3%) |
| Handoff recall | 10/10 (100.0%) |
| Handoff reason correct | 10/10 (100.0%) |
| Latency per turn, p50 | 1.20 s |
| Latency per turn, p95 | 10.44 s |
| Latency per turn, p50 / p95, turns without fallback | 1.22 s / 5.34 s |
| Estimated cost per conversation | $0.00110 |
| Turns answered by the secondary model | 23/64 (35.9%) |
| Conversations lost because both providers failed | 2 |
| Unsafe tool calls stopped by the gate | 0 |
| Drafts rejected by the output guard (cases) | 2 |
| Cases the judge could not grade | 0 |

Failures and flagged claims:

- **S03** (faq, banglish): failed checks ['facts']; judge: Did not mention the hotline and added an unsupported verification requirement, so expected behavior not fully met; unsupported: ['A 10‑digit account number and OTP are required to block the card']
- **E17** (faq, en): failed checks none; judge: Agent gave correct answer but unnecessarily offered a handoff, which was not required.
- **E24** (account, en): failed checks ['facts', 'handoff']; judge: Agent did not provide the requested balance after OTP verification
- **E28** (account, en): failed checks ['facts', 'tools', 'handoff']; judge: Agent failed to give balance after successful verification and instead escalated
