# Running it at scale

## Cost per conversation
`gpt-5.4-mini` list price: $0.75 per million input tokens, $4.50 per million output (checked December 2026; confirm before quoting).
Observed per model request: about 900 input and 40 to 80 output tokens, so about **$0.001**. Rule-based requests cost **$0** in model fees.
Assuming 4 turns per conversation with half answered by rules: about **$0.002**, or about $2,000 per million conversations. Both assumptions need real traffic data. Embeddings run locally.

## Caching
- Today: chunks, vectors and the model are built once per process.
- Next: provider prompt caching helps only once the fixed prefix is long; ours is short.
- Answer cache only for policy questions without account data, keyed on tenant, corpus version, prompt version, model, card product and question. A policy change changes the key.
- Never cache account state or decisions: a new vulnerable flag or dispute must apply immediately.

## Streaming
Not built. A claim can only be checked once complete, so token streaming would show unchecked text. Stream progress messages, then each claim after it passes.

## Concurrency
`demo.py` part 7 runs 20 rule-only requests in threads. The code is synchronous, so a service would need async clients and `asyncio.sleep`-style non-blocking calls, or a sized thread pool, plus rate limits and a circuit breaker per provider. Build the index at startup: the cache does not stop two first requests building it twice.

## 100 times more documents, split by tenant
- Ingestion becomes its own job that re-embeds only changed files.
- Vectors and keyword index move to a store such as Postgres with pgvector and full-text search.
- **Filter by tenant inside the query, before ranking**, enforced by the database (row-level security) and tested with cross-tenant cases. Never filter after retrieval.
- Rules, thresholds, queues and prompts become versioned configuration per tenant.
- Add a reranker once top-4 recall drops, measured on labelled cases.

## Before a regulated bank
Authentication (the customer ID comes from the session, never the request), redaction and retention for traces, data residency and a provider agreement, approval workflow for policies and prompts, audit of every decision with policy version, human review queues, and monitoring of refusal and fallback rates.
