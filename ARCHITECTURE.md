# Architecture

## Diagram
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
