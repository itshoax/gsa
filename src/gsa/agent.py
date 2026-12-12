"""One question in, one schema-valid Response out."""
import re
import sys

from gsa import llm
from gsa.ingestion import load_chunks
from gsa.retrieval import search
from gsa.rules import classify, claim, decide
from gsa.schemas import Account, Claim, Decision, Response
from gsa.tools import CustomerNotFound, UpstreamTimeout, get_account_state, raise_service_request
from gsa.tracing import error, note, stage, trace

NEEDS_ACCOUNT = {"limit", "annual_fee"}
ATTEMPTS = 2
SHARED_FIELDS = ("card_product", "current_limit", "statement_balance", "minimum_due", "due_date")


def fetch_account(customer_id: str) -> dict | None:
  """None after repeated timeouts. Bad data raises: we never decide on it."""
  for _ in range(ATTEMPTS):
    try:
      with stage("account"):
        record = get_account_state(customer_id)
    except UpstreamTimeout:
      error("account: UpstreamTimeout")
      continue
    Account.model_validate(record)
    return record
  return None


def numbers(text: str) -> set[str]:
  return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def grounded(claims: list[Claim], chunks: list[dict], record: dict | None) -> bool:
  """Each claim cites only what the model was given, and its numbers appear there.

  ponytail: checks sources and figures, not meaning; an entailment check is the upgrade.
  """
  sources: dict[str, str] = {}
  for c in chunks:
    sources[c["doc_id"]] = sources.get(c["doc_id"], "") + " " + c["text"]
  if record:
    sources["account"] = " ".join(str(v) for v in record.values())
  return all(
    "score" not in cl.text.lower()  # internal thresholds sit in the corpus and must not reach a customer
    and set(cl.citations) <= sources.keys()
    and numbers(cl.text) <= numbers(" ".join(sources[i] for i in cl.citations))
    for cl in claims
  )


def from_policy(question: str, record: dict | None) -> Decision:
  with stage("retrieval"):
    chunks = search(question)
  note(chunks=[c["id"] for c in chunks])
  # only what a policy answer needs: no name, id, score or flags leave the machine
  shared = {k: record[k] for k in SHARED_FIELDS} if record else None
  with stage("llm"):
    result = llm.answer_from_policy(question, chunks, shared)
  claims = result.claims
  note(model=result.model, input_tokens=result.input_tokens, output_tokens=result.output_tokens)
  # fail closed: one bad claim rejects the whole answer
  if claims and grounded(claims, chunks, shared):
    return Decision(outcome="answer", claims=claims)
  if claims:
    error("grounding: claim rejected")
  return Decision(outcome="refuse", queue="GENERAL")


def respond(decision: Decision, customer_id: str, question: str, unavailable: bool = False) -> Response:
  claims = list(decision.claims)
  request_id = None
  if decision.queue:
    # ponytail: no idempotency, so a repeated message opens a second ticket
    with stage("ticket"):
      ticket = raise_service_request(customer_id, decision.queue, question[:200])
    request_id = ticket["request_id"]
    days = max(1, ticket["sla_hours"] // 24)
    claims.append(claim(f"Reference {request_id}: our team will act within {days} working day(s).",
                        "POL-SVC-006"))

  known = {c["doc_id"] for c in load_chunks()} | {"account"}
  assert all(set(c.citations) <= known for c in claims), "citation to an unknown source"

  lines = [f"{c.text} [{', '.join(c.citations)}]" for c in claims]
  if unavailable:
    lines.insert(0, "I can't reach your account details right now, so I won't guess. "
                    "I've passed your question to a colleague.")
  elif decision.outcome == "refuse":
    lines.insert(0, "I can't help with that from our approved policies.")
  return Response(**decision.model_dump(exclude={"claims"}), claims=claims, message="\n".join(lines),
                  request_id=request_id, account_unavailable=unavailable)


def answer(customer_id: str, question: str) -> Response:
  # either tool can find the id unknown: after a timeout, the ticket is the first to notice
  # ponytail: the raw question is logged; redact personal data before this goes near a bank
  with trace(customer_id=customer_id, question=question[:200]):
    try:
      response = handle(customer_id, question)
    except CustomerNotFound:
      error("CustomerNotFound")
      response = Response(outcome="refuse", message="I couldn't find that customer account.")
    note(outcome=response.outcome, queue=response.queue, ticket=response.request_id,
         citations=sorted({i for c in response.claims for i in c.citations}))
    return response


def handle(customer_id: str, question: str) -> Response:
  record = fetch_account(customer_id)
  if record is None and classify(question) in NEEDS_ACCOUNT:
    return respond(Decision(outcome="raise_request", queue="GENERAL"), customer_id, question, True)

  account = Account.model_validate(record) if record else None
  try:
    decision = decide(question, account) or from_policy(question, record)
  except llm.LLMUnavailable:
    # no raw policy quoted: sections contain internal thresholds the customer must not see
    response = respond(Decision(outcome="raise_request", queue="GENERAL"), customer_id, question)
    response.message = f"I can't answer that right now, so I've passed it to a colleague.\n{response.message}"
    return response
  return respond(decision, customer_id, question)


if __name__ == "__main__":
  print(answer(sys.argv[1], sys.argv[2]).message)
