"""Score results/leads.json against eval/expected.json.

expected.json holds PARTIAL leads: only the fields that lead is meant to test.
A few keys are checks rather than fields:
  reply_asks_budget       true -> the draft asks for the budget; false -> it does not
  review_reasons_contain  this text appears in one of the review reasons
Keys starting with "_" (_why, _by) are notes for people and are skipped.

  python eval/score.py [results/leads.json] [eval/expected.json]
Exit code 1 if any check fails, so it can gate a CI run.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import rules_check

ROOT = Path(__file__).resolve().parent.parent


def check(field, want, lead):
    if field == "reply_asks_budget":
        got = "what budget" in (lead.get("reply_draft") or "").lower()
        return got == want, got
    if field == "review_reasons_contain":
        reasons = lead.get("review_reasons") or []
        return any(want in r for r in reasons), reasons
    got = lead.get(field, "<missing>")
    return got == want, got


def score(results_path, expected_path):
    results = {l["lead_id"]: l for l in json.loads(Path(results_path).read_text(encoding="utf-8"))}
    expected = json.loads(Path(expected_path).read_text(encoding="utf-8"))
    passed, total, by_field, failures = 0, 0, Counter(), []
    for exp in expected:
        lid = exp["lead_id"]
        lead = results.get(lid)
        for field, want in exp.items():
            if field.startswith("_") or field == "lead_id":
                continue
            total += 1
            if lead is None:
                ok, got = False, "<lead missing>"
            else:
                ok, got = check(field, want, lead)
            if ok:
                passed += 1
            else:
                by_field[field] += 1
                failures.append(f"{lid:12} {field:22} want {want!r}\n{'':35}got  {got!r}")
    return passed, total, len(expected), by_field, failures


def main():
    results_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "leads.json"
    expected_path = sys.argv[2] if len(sys.argv) > 2 else ROOT / "eval" / "expected.json"
    passed, total, n_leads, by_field, failures = score(results_path, expected_path)
    for f in failures:
        print("FAIL", f)
    if by_field:
        print("\nfailures by field:", dict(by_field))
    print(f"\n{passed}/{total} checks passed across {n_leads} expected leads")
    rules_ok = rules_check.report(results_path, ROOT / "pack")
    return 0 if passed == total and rules_ok else 1


if __name__ == "__main__":
    sys.exit(main())
