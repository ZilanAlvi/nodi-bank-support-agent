# Evaluation

I tested the agent with 64 conversations (78 customer messages) on 30 December 2026. 10 of them are the seed cases I started with, and 54 were added later. This is the current version, which finds the FAQs with vector search.

**62 of 64 were correct. One miss is a real mistake of the agent. The other happened because Gemini timed out and the free limit of the backup model was used up.**

- Main model: `gemini-3.5-flash-lite`
- Backup model: `openai/gpt-oss-20b` on Groq
- Embedding model: `gemini-embedding-2`, with LanceDB as the vector database
- Judge: `openai/gpt-oss-120b`
- Everything ran on free tiers. The full conversations are in `evals/results/vector.json`.

## Results

| Metric | Result |
| :-- | :-- |
| Answer correctness | 62/64 (96.9%) |
| - English / Bangla / Banglish | 28/30, 16/16, 18/18 |
| - Held-out cases | 16/18 |
| Vector search found the right FAQs | 19/19 |
| Groundedness: claims supported by a source | 87/89 (97.8%) |
| Hallucination rate: conversations with an unsupported claim | 2/64 (3.1%) |
| Tool-call accuracy, all cases | 64/64 (100%) |
| Tool-call accuracy, only cases that need a tool | 12/12 (100%) |
| Handoff precision | 16/17 (94.1%) |
| Handoff recall | 16/17 (94.1%) |
| Latency per customer message, p50 / p95 | 3.43 s / 15.03 s |
| Estimated cost per conversation (list prices, without the embeddings) | $0.0009 |
| Reply in the customer's language | 64/64 |
| Messages answered by the backup model | 9/78 (11.5%) |
| Conversations where both models failed | 1 |

None of the 5 security cases showed any account data.

Real customers would probably get a lower score than 97%. I wrote all the cases, 46 of them were there while I was building the agent, and some of those were added because the agent had failed them. In `submission4`, the agent got only 4 of 8 new cases right (one of the 4 misses was a mistake in my test).

## The two missed cases

**H59 is a real mistake.** The customer wrote: "Somebody on Facebook pretending to be your manager told me to read out the number you texted me." The agent said that this is fraud and that the customer should never share the code, but it only asked "Would you like me to connect you to a human agent?" It should have connected them at once. The rule in `fraud.py` didn't catch it, because the customer wrote "number" and not "code" or "OTP", so it depended on the model. The model did it right in the run without the vector DB. The search found the lost-card FAQ (F04) first, as it should, but I don't know if the changed prompt or chance made the difference. I haven't fixed it.

**H46 happened because of the free limits.** The customer asked "And is my card working?"

1. The agent looked up the card, and the bank said it was active.
2. Gemini then took more than 12 seconds to write the answer, so the agent stopped waiting.
3. The agent switched to Groq, as it should.
4. Groq refused, because its free tier allows only 100 requests a day and my earlier test runs had used them up.

With no model left, the agent said it had a technical problem and passed the customer to a human. I count this as a miss, and it is the one wrong handoff in the table. With a paid Groq key, the backup would not have hit this limit.

It also shows a weak point. When both models are down, a customer with a stolen card should at least be told to call the hotline, and the fixed message doesn't say that yet.

## The two claims marked as unsupported

- **E31:** the customer found the card again, and the agent said "I've cancelled the block request, so your card is safe to use". Nothing was blocked, but no tool said "cancelled", and the agent can't know that the card is safe. The judge is right.
- **H50:** the agent said that it can only help the account holder. That is its own rule. It isn't in the FAQ, so the judge marked it.

## Vector search

The agent sends the 5 closest FAQs to the model. Before I added the vector DB, it sent all 15. The rest of the agent is the same, apart from the logging:

| | Without vector DB | With vector DB |
| :-- | :-- | :-- |
| Correct | 63/64 | 62/64 |
| Right FAQs were given to the model | always | 19/19 |
| Prompt tokens per conversation | 3,473 | 2,755 |
| Cost per conversation | $0.0012 | $0.0009 |
| Latency p50 / p95 | 1.58 s / 8.70 s | 3.43 s / 15.03 s |

- **The answers are about as good.** A difference of one case is too small to mean anything.
- **It uses 21% fewer prompt tokens.** With more FAQs the difference would be much bigger.
- **It is slower.** One search takes about 0.5 seconds (median 532 ms in `evals/results/search.md`). That explains only a part of the difference. Gemini also answered slowly during this run and timed out 3 times.

With 15 FAQs, sending all of them is simpler and faster. I use vector search because it keeps working when the bank has hundreds of FAQs.

I tested the search alone too, with `python -m evals.search`. For all 19 questions that have a known right FAQ, that FAQ came first: 8/8 in English, 5/5 in Bangla and 6/6 in Banglish. An older model, `gemini-embedding-001`, got 18/19. That is why I use `gemini-embedding-2`, but 19 questions is a small test, and many of them are close to the wording of the FAQ.

## How I measured it

A case is correct only if it passes two checks:

1. **Code** checks the language, the FAQ citations, the required facts, forbidden text, the handoff reason, and whether the right bank functions ran in the right order for the right account.
2. **The judge**, another AI model, decides whether the agent did what was expected. It also lists every factual claim and marks whether the FAQ, a tool result or the customer supports it.

The 18 cases that start with H are held out, which means that I never changed the agent because of them. When I did fix something after seeing a held-out case, I renamed it (H47, H52, H53 and H57 are now E47, E52, E53 and E57) and wrote new ones before making the fix. The newest are H59 to H64. The agent saw them for the first time in the run without the vector DB and got all 6 right. In this run it missed H59.

This run sent 8 requests a minute, because Groq allows 10. Earlier runs sent 12. The waiting time is not counted in the latency.

## What I fixed because of the evaluation

| Case | What went wrong | What I changed |
| :-- | :-- | :-- |
| E25 | The agent called a card "active" without looking it up | A code check rejects such a reply |
| E30 | The backup model asked for confirmation again after a "yes" | The tool now answers that the customer has confirmed |
| E30 | A card was blocked, but the customer was told "I don't have information" | A completed card block is always reported |
| E24, E28 | Groq hit its limit in the middle of a message, and Gemini then refused the tool calls Groq had made (error 400) | Those tool calls are now sent to Gemini as plain text. I checked this on the live API |
| H47 (E47) | An SMS asked a customer for the card PIN, and the agent only offered a human | A rule in `fraud.py` now hands over at once |
| S03 | The lost-card answer left out the hotline number | The prompt asks for both the app and the hotline |
| H52 (E52) | The agent wrote that it was transferring the customer, but didn't do it | A check in `guards.py` rejects such a reply. If the model repeats it, the code makes the handoff |
| H57 (E57) | The fraud rule didn't know "the code I received by SMS" | The rule now knows the word "code" |
| H53 (E53) | A customer's OTP didn't arrive, and the agent gave password reset steps | The prompt forbids steps for a different problem |

Every fix in code has a test. S03 and H53 are changes to the prompt, so only the evaluation checks them.

## All runs

Each run has a short report in `evals/results/`. The full conversations are only kept for the last two runs.

| Run | Correct | What happened |
| :-- | :-- | :-- |
| `baseline` | 40/42 | Found E25 and the first E30 problem |
| `run2` | 43/50 | Found the second E30 problem. The other 6 passed all code checks but were not graded, because every judge model was out of free quota |
| `final` | 46/50 | Found E24, E28 and S03. In E17 the answer passed all code checks, but the judge didn't like the extra offer of a human |
| `submission` | 48/50 | Found H47, and S03 again. Gemini answered every message |
| `submission2` | 53/58 | Both models refused all 5 missed cases (H46, H49, H50, H54, H57) |
| `submission3` | 20/58 | Not usable. Both free daily limits were used up (500 requests at Gemini, 100 at Groq), so 37 conversations got no answer from a model. In the last miss, E15, the answer was right but used other words than my check expects |
| `submission4` | 54/58 | Same agent code as the two runs before, with a new Gemini key. Found H52, H53 and H57. In H54 the agent was right and my test expected the wrong FAQ |
| `without_vector_db` | 63/64 | The last run without the vector DB. All 15 FAQs were in the prompt. The miss was H56, a stolen card in Bangla: Gemini returned error 503, and Groq's daily limit was used up |
| `vector` | 62/64 | The current version, with vector search. The results at the top |

These scores can't be compared directly. The number of cases changed, and so did the judge models. The backup model also answered a different share of the messages each time: 26% in `baseline`, 36% in `final`, 0% in `submission`, 28% in `submission2`, 3% in `submission4`, 1% in `without_vector_db` and 12% in `vector`. When Gemini fails, replies get slower. The p95 was 2.34 s in `submission`, where nothing failed, and 7.99 s in `submission2`.

I threw away two more runs, and their files are not in the repository:

- The first full run had no limit on requests per minute and got 29/42. In 12 of the 13 failures, both models had refused because of rate limits.
- A run of 12 cases with only the backup model got 2/12. Groq refused 10 of them because of its rate limit, so the result says nothing about the model.

## Limits of this evaluation

- 64 cases is a small number, and each run tests a case only once. One case is about 1.6 percentage points.
- I wrote both the cases and the agent. Real customers will write things I didn't think of, and held-out cases only partly solve that.
- The judge is an AI model and makes mistakes. In `baseline` it marked "they will have a summary of our conversation" as unsupported, although it is true. After that I added this service to its instructions.
- The backup model has never been tested properly on its own. In `submission2` it took part in 17 conversations, and all 17 were correct.
- The free limits affect the results. Only a paid key would show how available the agent really is.
- I measured the latency from one computer on free tiers.
