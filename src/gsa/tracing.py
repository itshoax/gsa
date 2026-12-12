"""One JSON line per request: stage timings, tokens, errors and outcome."""
import json
import logging
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from gsa.config import settings

TRACE_FILE = Path(__file__).parents[2] / "traces" / "requests.jsonl"
# a ContextVar, not a global, so concurrent requests do not write into each other's trace
_current: ContextVar[dict | None] = ContextVar("trace", default=None)

TRACE_FILE.parent.mkdir(exist_ok=True)
log = logging.getLogger("gsa.trace")
log.setLevel(logging.INFO)
log.addHandler(logging.FileHandler(TRACE_FILE, delay=True))  # opened on first write
log.propagate = False  # keep trace lines off the terminal


@contextmanager
def trace(**fields):
  record = {
    "trace_id": uuid.uuid4().hex[:12],
    "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "prompt_version": settings.prompt_version,
    **fields,
    "stages_ms": {},
    "errors": [],
  }
  token = _current.set(record)
  start = time.perf_counter()
  try:
    yield record
  except Exception as e:
    record["errors"].append(f"unhandled: {type(e).__name__}")
    raise
  finally:
    record["total_ms"] = round((time.perf_counter() - start) * 1000)
    _current.reset(token)
    log.info(json.dumps(record))


@contextmanager
def stage(name: str):
  start = time.perf_counter()
  try:
    yield
  finally:
    if record := _current.get():
      ms = round((time.perf_counter() - start) * 1000)
      record["stages_ms"][name] = record["stages_ms"].get(name, 0) + ms


def note(**fields) -> None:
  if record := _current.get():
    record.update(fields)


def error(message: str) -> None:
  if record := _current.get():
    record["errors"].append(message)
