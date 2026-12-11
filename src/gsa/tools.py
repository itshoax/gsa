import json
import os
import random
import time
from pathlib import Path

from gsa.schemas import Account

ACCOUNTS = Path(__file__).parents[2] / "data" / "accounts.json"
LATENCY = 0.4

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
  Account.model_validate(customer)
  return customer

def raise_service_request(customer_id: str, category: str, summary: str) -> dict:
  pass

def _find_customer(customer_id: str) -> dict:
  accounts = json.loads(ACCOUNTS.read_text())
  if customer_id not in accounts:
    raise CustomerNotFound(customer_id)
  return accounts[customer_id]

def _simulate_latency():
  time.sleep(LATENCY)

def _simulate_timeout():
  if random.random() < float(os.getenv("TIMEOUT_RATE", 1 / 12)):
    raise UpstreamTimeout("get_account_state timed out")
