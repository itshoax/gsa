from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Account(BaseModel):
  """One account record, as the upstream returns it."""

  avg_utilisation_3m: float
  behavioural_score: int
  card_product: Literal["Classic", "Signature"]
  card_year_spend: int
  current_limit: int
  customer_id: str
  due_date: date
  kyc_last_done: date
  kyc_risk_band: Literal["low", "medium", "high"]
  last_limit_increase_date: date | None
  minimum_due: int
  months_repayment_history: int
  name: str
  open_dispute: bool
  statement_balance: int
  vulnerable_flag: bool


class Claim(BaseModel):
  """One factual sentence. It cannot exist without a source."""

  text: str
  citations: list[str] = Field(min_length=1)  # policy IDs, or "account"


class Decision(BaseModel):
  outcome: Literal["answer", "decline_with_reason", "raise_request", "refuse"]
  claims: list[Claim] = []
  reason_code: str | None = None  # POL-GOV-009 Appendix A
  queue: str | None = None  # POL-SVC-006; set when a human has to act


class Response(Decision):
  """What the caller gets back, on success and on every failure."""

  message: str
  request_id: str | None = None
  account_unavailable: bool = False
