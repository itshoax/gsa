import json
import random
import time
import uuid
from pathlib import Path
from gsa.config import settings

ACCOUNTS = Path(__file__).parents[2] / "data" / "accounts.json"
LATENCY = 0.4
QUEUES = {
  "CARDS_URGENT": 4,
  "DISPUTES": 48,
  "SELFSERVE": 24,
  "CREDIT_OPS": 72,
  "PAYMENTS": 48,
  "COMPLAINTS": 120,
  "GENERAL": 24,
}

class CustomerNotFound(Exception):
  pass


class UpstreamTimeout(Exception):
  pass


class InvalidCategory(Exception):
  pass

def get_account_state(customer_id: str) -> dict:
  _simulate_latency()
  _simulate_timeout()
  customer = _find_customer(customer_id)
  return customer

def raise_service_request(customer_id: str, category: str, summary: str) -> dict:
  _find_customer(customer_id)
  if category not in QUEUES:
    raise InvalidCategory(category)
  return {
    "request_id": f"SR-{uuid.uuid4().hex[:8].upper()}",
    "queue": category,
    "sla_hours": QUEUES[category],
  }

def _find_customer(customer_id: str) -> dict:
  accounts = json.loads(ACCOUNTS.read_text())
  if customer_id not in accounts:
    raise CustomerNotFound(customer_id)
  return accounts[customer_id]

def _simulate_latency():
  time.sleep(LATENCY)

def _simulate_timeout():
  if random.random() < settings.timeout_rate:
    raise UpstreamTimeout("get_account_state timed out")

# print(get_account_state('CUST-2000'))
# print(raise_service_request('CUST-2000', "CARDS_URGENT", "NA"))
