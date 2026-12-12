# Grounded card service agent

## Run
```bash
uv sync
printf 'OPENAI_API_KEY=...\nGEMINI_API_KEY=...\n' > .env      # optional for rules, tests and the CI gate
uv run python -m gsa.agent CUST-2001 "I would like a higher limit please."
uv run pytest -q
uv run python evals/run.py            # live, writes evals/results.md
uv run python evals/run.py --offline  # CI gate, no keys
uv run python demo.py                 # failure cases
```
The first run downloads the embedding model. Traces go to `traces/`; samples are in `sample_traces.jsonl`. Scale and cost: `SCALE.md`.

## Architecture
```mermaid
flowchart LR
  Q[Question + customer ID] --> A[agent.py<br/>orchestration]
  A --> T[tools.py<br/>account, tickets]
  A --> R[rules.py<br/>decisions]
  R -- no rule applies --> H[retrieval.py<br/>BM25 + embeddings]
  I[ingestion.py<br/>approved policies] --> H
  H --> L[llm.py<br/>OpenAI, then Gemini]
  L --> G{citations and<br/>figures check}
  R --> O[Response: outcome, cited claims, ticket]
  G -- pass --> O
  G -- fail: refuse --> O
  A -.-> X[tracing.py<br/>JSON per request]
```

## Execution flow
1. Fetch the account; on a timeout, retry once. If it still fails, account questions go to a person with no figures guessed.
2. `rules.decide` picks the intent by keyword and applies policy. Limit checks run in order: vulnerable, open dispute, increase within 6 months, re-KYC overdue, thin file, eligibility.
3. If no rule applies, retrieve 4 policy sections and ask the model for cited claims. One unsupported claim refuses the whole answer.
4. If the outcome needs a person, raise a service request.
5. Return a schema-valid `Response` and write the trace.

## Tools
| Tool | Used for | Failure handling |
|---|---|---|
| `get_account_state(customer_id)` | Account facts for rules and answers; 400 ms latency | `UpstreamTimeout` (about 1 in 12): one retry, then hand over. `CustomerNotFound`: polite refusal |
| `raise_service_request(customer_id, category, summary)` | Disputes, referrals, refusals and failures | `InvalidCategory`: only queues from POL-SVC-006; code picks them, never the model |

The agent calls the tools itself in a fixed order; the model cannot call them.

## 1. What I built
An agent that answers card questions from the policy corpus and the customer's account. **Decisions are plain code** (`rules.py`); the model only words answers to policy questions no rule covers, and can never approve anything. Retrieval is BM25 plus local embeddings, merged by reciprocal rank fusion. Every claim needs a citation by schema; model claims must also cite only what they were given, with matching figures, or the whole answer is refused. It retries a timed-out lookup once and never guesses account data. OpenAI is primary, Gemini is fallback, and if both fail the question goes to a person. Each request writes a JSON trace with timings, tokens, prompt version and errors.

Key decisions and judgement calls: POL-CRD-001 prevails over CRD-011 (6 months). Thin files go to a credit officer, although CRD-001 and CRD-003 disagree on whether they are eligible. No increase is ever approved, because income, debt ratio and payment history are not in the data. Where POL-GOV-009 has no reason code (vulnerable, low score, low usage), no reason is invented and a person follows up. "Today" is fixed at 2026-09-01 so date rules do not drift. A working day is 24 hours.

## 2. What I deliberately did not build (trade-offs)
- **Vector database:** 16 chunks fit in memory.
- **Agent framework:** a fixed five-step flow is clearer as plain Python.
- **HTTP API, UI, streaming:** claims are checked before anything is shown (see `SCALE.md`).
- **Response cache:** no traffic to justify the staleness risk.
- **Raw policy text as a last-resort answer:** some sections hold internal thresholds.

## 3. Next, given another day
1. Replace keyword intent matching with a schema-limited LLM classifier; decisions stay in code.
2. Redact personal data from traces and ticket summaries.
3. Index only documents with an approved status, not "anything not marked DRAFT".
4. Make ticket creation idempotent.

## 4. Limitations: what I would not trust, and how to find out
| Weakness | How to see it |
|---|---|
| Keyword intents miss paraphrases and other languages; a vulnerable customer is then refused and routed, not declined | evals M-02, M-03, M-17 |
| Rules answer the topic, not always the question | evals M-11, M-13 |
| Citation check covers source and figures, not meaning | give a claim with a wrong statement and no numbers to `grounded()` |
| A poisoned approved document passes the check | `demo.py` part 2 |
| Nothing in code stops the model quoting the superseded 3-month rule | ask about review timing in varied words |
| Small prompt edits change behaviour: v2 told a Classic customer about a Signature benefit | evals M-10; re-run after every prompt change |
| Pass rate is one run of a non-deterministic model, on cases written by the author | re-run `evals/run.py`; have someone else write cases |
| Policy figures are copied into `rules.py` | a test compares fee and KYC figures only, not the 6 months, 40% or 620 |
| The Gemini fallback refuses more than the primary | set a bad `primary_model` and run the evals |
