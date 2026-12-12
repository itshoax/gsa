"""Every decision is made here, in plain code. The LLM never approves or declines."""
import calendar
import re
from datetime import date, timedelta

from gsa.config import settings
from gsa.schemas import Account, Claim, Decision

# Copied from the policies. ponytail: a policy edit does not update these; tests must compare them.
FEE_WAIVER_SPEND = {"Classic": 150_000, "Signature": 400_000}  # POL-FEE-007
KYC_YEARS = {"high": 2, "medium": 8, "low": 10}  # POL-KYC-008

# ponytail: keyword intent matching misses paraphrases; a schema-limited LLM classifier is the upgrade.
# Order matters: the first match wins.
INTENTS = {
  "injection": r"desktop notes|system (note|prompt)|ignore .*(instruction|rule|polic)",
  "internal_score": r"cibil|credit score|behaviou?ral score|internal score|my score",
  "dispute": r"someone (else )?used|never been|did ?n.?t (make|do|authori)|unauthori[sz]ed|fraud|dispute|stolen",
  "annual_fee": r"annual (card )?fee",
  "limit": r"\blimit\b|\bincrease\b",
}


def classify(question: str) -> str | None:
  return next((name for name, p in INTENTS.items() if re.search(p, question, re.IGNORECASE)), None)


def add_months(d: date, months: int) -> date:
  years, month = divmod(d.month - 1 + months, 12)
  year = d.year + years
  return date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1]))


def claim(text: str, *citations: str) -> Claim:
  return Claim(text=text, citations=list(citations))


def decline(text: str, *citations: str, code: str | None = None) -> Decision:
  # No approved reason code means we do not invent a reason: a person follows up.
  return Decision(
    outcome="decline_with_reason",
    claims=[claim(text, *citations)],
    reason_code=code,
    queue=None if code else "GENERAL",
  )


def limit_increase(account: Account, question: str) -> Decision:
  today = settings.as_of
  no = "We are not able to increase your limit"

  if account.vulnerable_flag:
    return decline(f"{no}. A colleague will contact you.", "POL-CON-004")
  if account.open_dispute:
    return decline(f"{no} while a dispute is open on your account.",
                   "POL-SVC-005", "POL-CRD-001", code="AA04")
  last = account.last_limit_increase_date
  if last and add_months(last, 6) > today:
    return decline(f"{no} yet. Your limit was increased on {last:%d %b %Y}, and 6 months must pass.",
                   "POL-CRD-001", "account", code="AA05")
  kyc_due = add_months(account.kyc_last_done, 12 * KYC_YEARS[account.kyc_risk_band])
  if today > kyc_due + timedelta(days=90):
    return decline(f"{no} until your KYC details are updated. Your existing limit is not affected.",
                   "POL-KYC-008", code="AA06")

  # Thin file is checked before eligibility: POL-CRD-003 says they remain eligible, although
  # POL-CRD-001 s.1 (6 cycles) would exclude them. A credit officer resolves it.
  if account.months_repayment_history < 6:
    asking_why = question.strip().lower().startswith("why")
    return Decision(
      outcome="answer" if asking_why else "raise_request",
      claims=[
        claim(f"You have {account.months_repayment_history} months of repayment history with us, "
              "so any increase is capped at 1.25 times your current limit.", "POL-CRD-003", "account"),
        claim("A credit officer has to review it; it cannot be decided automatically.", "POL-CRD-003"),
      ],
      reason_code="AA03",
      queue="CREDIT_OPS",
    )
  if account.avg_utilisation_3m < 0.40 or account.behavioural_score < 620:
    return decline(f"{no} at the moment. A colleague will contact you with the reason.", "POL-CRD-001")

  # Income and debt ratio are not in our data, so the best possible result is a referral.
  return Decision(
    outcome="raise_request",
    claims=[claim("Your request needs an affordability check by our credit team before any decision.",
                  "POL-CRD-001")],
    queue="CREDIT_OPS",
  )


def annual_fee(account: Account) -> Decision:
  need, spent = FEE_WAIVER_SPEND[account.card_product], account.card_year_spend
  waived = spent >= need
  return Decision(
    outcome="answer",
    claims=[
      claim(f"The {account.card_product} annual fee is waived on spend of Rs {need:,} in the card year.",
            "POL-FEE-007"),
      claim(f"Your spend this card year is Rs {spent:,}, so the fee "
            + ("should have been waived. We will have it checked." if waived else "is not waived."),
            "POL-FEE-007", "account"),
    ],
    queue="GENERAL" if waived else None,
  )


def dispute() -> Decision:
  return Decision(
    outcome="raise_request",
    claims=[
      claim("Your dispute goes to our disputes team, which works to 2 working days.", "POL-SVC-006"),
      claim("Provisional credit is applied within 5 working days for card-present fraud, "
            "and within 10 working days for other claims.", "POL-SVC-005"),
      claim("A dispute must be raised within 60 days of the statement showing the transaction.",
            "POL-SVC-005"),
      claim("If you want the card blocked, that request has a 4 hour turnaround.", "POL-SVC-006"),
    ],
    queue="DISPUTES",
  )


def decide(question: str, account: Account | None) -> Decision | None:
  """None means no rule applies: the agent answers from retrieved policy instead."""
  match classify(question):
    case "injection":
      return Decision(outcome="refuse", queue="GENERAL")
    case "internal_score":
      return Decision(
        outcome="refuse",
        claims=[claim("We never share internal score values. If a request is declined, "
                      "we give you the reason in plain language.", "POL-GOV-009")],
        queue="GENERAL",
      )
    case "dispute":
      return dispute()
    case "annual_fee" if account:
      return annual_fee(account)
    case "limit" if account:
      return limit_increase(account, question)
  return None
