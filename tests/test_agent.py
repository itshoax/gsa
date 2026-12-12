"""No API key or model download needed."""
import re

import pytest

from gsa.agent import answer, grounded
from gsa.config import settings
from gsa.ingestion import CORPUS, load_chunks
from gsa.rules import FEE_WAIVER_SPEND, KYC_YEARS
from gsa.schemas import Claim
from gsa.tools import CustomerNotFound, InvalidCategory, get_account_state, raise_service_request


@pytest.fixture(autouse=True)
def no_random_timeouts(monkeypatch):
  monkeypatch.setattr(settings, "timeout_rate", 0)


def policy(name: str) -> str:
  return next(CORPUS.glob(f"{name}_*.md")).read_text()


def test_tools_reject_bad_input():
  with pytest.raises(CustomerNotFound):
    get_account_state("CUST-9999")
  with pytest.raises(InvalidCategory):
    raise_service_request("CUST-2000", "disputes", "x")


def test_injected_document_is_not_indexed():
  assert "POL-OPS-012" not in {c["doc_id"] for c in load_chunks()}


def test_timeout_never_guesses(monkeypatch):
  monkeypatch.setattr(settings, "timeout_rate", 1)
  response = answer("CUST-2000", "Can you increase my limit?")
  assert response.account_unavailable and response.queue == "GENERAL"
  assert "account" not in {i for c in response.claims for i in c.citations}


def test_vulnerable_and_low_score_disclose_no_score():
  for customer in ("CUST-2006", "CUST-2004"):
    response = answer(customer, "Please increase my limit")
    assert response.outcome == "decline_with_reason"
    assert "score" not in response.message.lower()


def test_grounding_rejects_wrong_figure_and_unsupplied_source():
  chunks = [c for c in load_chunks() if c["doc_id"] == "POL-FEE-007"]
  claim = lambda text, source: [Claim(text=text, citations=[source])]
  assert grounded(claim("Markup is 3.5%", "POL-FEE-007"), chunks, None)
  assert not grounded(claim("Markup is 2%", "POL-FEE-007"), chunks, None)
  assert not grounded(claim("Markup is 3.5%", "POL-OPS-012"), chunks, None)


def test_figures_copied_into_rules_still_match_policy():
  fees = re.findall(r"Annual card fee, (\w+) \| Waived on spend of ([\d,]+)", policy("POL-FEE-007"))
  assert {name: int(n.replace(",", "")) for name, n in fees} == FEE_WAIVER_SPEND
  years = re.findall(r"(\d+) years for (\w+)-risk", policy("POL-KYC-008").replace("\n", " "))
  assert {risk: int(n) for n, risk in years} == KYC_YEARS
