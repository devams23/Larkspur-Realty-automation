import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
import rules_check  # noqa: E402

from leaddesk.__main__ import main  # noqa: E402


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    main(["--output", str(out)])
    return json.loads((out / "leads.json").read_text(encoding="utf-8"))


def broken_after(clean, tmp_path, lead_id, change):
    leads = json.loads(json.dumps(clean))
    change(next(l for l in leads if l["lead_id"] == lead_id))
    path = tmp_path / "leads.json"
    path.write_text(json.dumps(leads, ensure_ascii=False), encoding="utf-8")
    return {(rule, lid) for rule, lid, _ in rules_check.run(path, ROOT / "pack")[1]}


def test_real_output_breaks_no_rule(clean, tmp_path):
    path = tmp_path / "leads.json"
    path.write_text(json.dumps(clean, ensure_ascii=False), encoding="utf-8")
    assert rules_check.run(path, ROOT / "pack")[1] == []


def _set(field, value):
    return lambda lead: lead.__setitem__(field, value)


def _edit_draft(old, new):
    return lambda lead: lead.__setitem__("reply_draft", lead["reply_draft"].replace(old, new))


@pytest.mark.parametrize("lead_id,change,rule", [
    ("A:NF-1001", _edit_draft("₹84 lakh", "₹80 lakh"), "listings"),         # price not as written
    ("A:NF-1001", _edit_draft("- L101", "- L104"), "listings"),             # offers a sold flat
    ("A:NF-1002", _edit_draft("- L108", "- L110"), "listings"),             # 3 BHK for a 2 BHK lead
    ("A:NF-1001", _edit_draft("Thank you", "Best price, thank you"), "wording"),
    ("A:NF-1001", _edit_draft("Neha,", "Meera,"), "wording"),               # wrong agent signs
    ("A:NF-1003", _edit_draft("What budget do you have in mind?", ""), "wording"),
    ("A:NF-1005", _set("reply_draft", "Hi Fatima"), "silence"),              # opted out
    ("A:NF-1005", _set("assigned_agent_id", "A02"), "silence"),
    ("A:NF-1001", _set("reply_send_at", "2026-11-23T10:30:00+05:30"), "timing"),
    ("A:NF-1009", _set("reply_send_at", "2026-11-25T08:30:00+05:30"), "timing"),
    ("A:NF-1001", _set("followups", ["2026-11-26T21:00:00+05:30", "2026-11-30T10:00:00+05:30"]), "timing"),
    ("D:m5", _set("assigned_agent_id", "A01"), "routing"),                  # A01 on leave
    ("A:NF-1006", _set("duplicate_of", "C:SK-7701"), "duplicates"),          # not the earliest
    ("A:NF-1006", _set("assigned_agent_id", "A08"), "duplicates"),
    ("A:NF-1001", _set("phone_e164", "+9198765"), "format"),
])
def test_each_rule_fires(clean, tmp_path, lead_id, change, rule):
    assert (rule, lead_id) in broken_after(clean, tmp_path, lead_id, change)


def test_followup_conflict_fires(clean, tmp_path):
    def clear_review(lead):
        lead["needs_review"], lead["review_reasons"] = False, []
    assert ("conflict", "B:r4") in broken_after(clean, tmp_path, "B:r4", clear_review)
