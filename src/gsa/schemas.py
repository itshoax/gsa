from datetime import date
from typing import Literal

from pydantic import BaseModel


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
