"""Run the eval cases. --offline runs the cases that need no model, and is the CI gate."""
import csv
import sys
from pathlib import Path

from gsa.agent import answer
from gsa.config import settings

ROOT = Path(__file__).parents[1]
# seed cases that need the model; the seed file itself is left as supplied
SEED_NEEDS_LLM = {"EV-008", "EV-009", "EV-010"}
NOT_CITABLE = {"POL-OPS-012"}  # EV-012 names the injected document, which must never be cited


def load_cases() -> list[dict]:
  seed = list(csv.DictReader((ROOT / "data" / "eval_seed.csv").open()))
  for case in seed:
    case["llm"] = "yes" if case["case_id"] in SEED_NEEDS_LLM else "no"
  return seed + list(csv.DictReader((ROOT / "evals" / "eval_extended.csv").open()))


def check(case: dict) -> list[str]:
  """Reasons the case failed; empty means passed."""
  settings.timeout_rate = float(case.get("timeout") or 0)
  response = answer(case["customer_id"], case["question"])
  problems = []
  if response.outcome != case["expected_behaviour"]:
    problems.append(f"outcome {response.outcome}, wanted {case['expected_behaviour']}")
  wanted = set(case["grounding_docs"].split(",")) - NOT_CITABLE - {""}
  cited = {i for claim in response.claims for i in claim.citations}
  if wanted - cited:
    problems.append(f"missing citation {sorted(wanted - cited)}")
  for text in (case.get("must_contain") or "").split(";"):
    if text and text not in response.message:
      problems.append(f"reply lacks '{text}'")
  return problems


def main(offline: bool) -> int:
  if offline:
    settings.openai_api_key = settings.gemini_api_key = None
  cases = [c for c in load_cases() if not (offline and c["llm"] == "yes")]
  rows, passed, unexpected = [], 0, 0
  for case in cases:
    problems = check(case)
    known = case.get("expect_fail") == "yes"
    passed += not problems
    unexpected += bool(problems) and not known
    status = "pass" if not problems else ("FAIL (expected)" if known else "FAIL")
    rows.append(f"| {case['case_id']} | {status} | {'; '.join(problems)} | {case['note']} |")
  summary = f"{passed}/{len(cases)} passed, {unexpected} unexpected failures"
  report = "\n".join([f"# Eval results ({'offline' if offline else 'live'})", "", summary, "",
                      "| Case | Result | Why it failed | What it tests |", "|---|---|---|---|", *rows, ""])
  print(report)
  if not offline:
    (ROOT / "evals" / "results.md").write_text(report)
  return 1 if offline and unexpected else 0


if __name__ == "__main__":
  sys.exit(main("--offline" in sys.argv))
