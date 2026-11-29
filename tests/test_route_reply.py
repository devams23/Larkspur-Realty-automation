import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from leaddesk.__main__ import main
from leaddesk.config import load_config
from leaddesk.pipeline import prepare
from leaddesk.replies import check_reply, draft_reply, pick_listings
from leaddesk.schedule import followup_times, reply_time

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config()
IST = timezone(timedelta(hours=5, minutes=30))


@pytest.mark.parametrize("arrived,sent", [
    ("2026-11-23 09:12", "2026-11-23 09:17"),   # daytime: +5 minutes
    ("2026-11-24 22:40", "2026-11-25 08:00"),   # night: next morning
    ("2026-11-25 07:55", "2026-11-25 08:00"),   # before 08:00: same morning
    ("2026-11-25 21:00", "2026-11-26 08:00"),   # 21:00 exactly is night
    ("2026-11-25 20:58", "2026-11-25 20:59"),   # never spill past 21:00
])
def test_reply_time(arrived, sent):
    got = reply_time(datetime.strptime(arrived, "%Y-%m-%d %H:%M").replace(tzinfo=IST), CONFIG["reply"])
    assert got.strftime("%Y-%m-%d %H:%M") == sent


def test_followups_are_day_3_and_7_after_the_reply_day():
    reply = datetime(2026, 11, 23, 9, 17, tzinfo=IST)
    got = [t.isoformat() for t in followup_times(reply, CONFIG["followups"])]
    assert got == ["2026-11-26T10:00:00+05:30", "2026-11-30T10:00:00+05:30"]


@pytest.fixture(scope="module")
def ctx():
    leads, ref, _ = prepare(CONFIG, ROOT / "pack")
    lead = next(l for l in leads if l["lead_id"] == "A:NF-1002")
    agent = next(a for a in ref["agents"] if a["agent_id"] == "A01")
    return lead, agent, ref


def test_good_draft_passes_the_checker(ctx):
    lead, agent, ref = ctx
    chosen, unavailable = pick_listings(lead, ref, 3)
    text = draft_reply(lead, agent, chosen, unavailable, CONFIG["reply"]["company"])
    assert check_reply(text, lead, agent, chosen, unavailable, CONFIG, ref) == []
    assert "sold" not in text.lower()


@pytest.mark.parametrize("tamper,problem", [
    (lambda t: t.replace("Thank you", "Best price, thank you"), "banned phrase"),
    (lambda t: t + "\nAlso see L101.", "not picked"),
    (lambda t: t.replace("₹72 lakh", "₹70 lakh"), "not quoted exactly"),
    (lambda t: t.replace("not available at the moment", "sold"), "sold"),
    (lambda t: t.replace("Neha,", "Pooja,"), "not signed"),
])
def test_checker_catches_a_bad_draft(ctx, tamper, problem):
    """What a language model might get wrong, the checker must catch."""
    lead, agent, ref = ctx
    chosen, unavailable = pick_listings(lead, ref, 3)
    text = tamper(draft_reply(lead, agent, chosen, unavailable, CONFIG["reply"]["company"]))
    problems = check_reply(text, lead, agent, chosen, unavailable, CONFIG, ref)
    assert any(problem in p for p in problems), problems


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_runs_give_identical_files(tmp_path):
    out = tmp_path / "results"
    main(["--output", str(out)])
    first = {p.name: _digest(p) for p in out.iterdir()}
    main(["--output", str(out)])
    assert {p.name: _digest(p) for p in out.iterdir()} == first


def test_scorer_passes_on_the_pack(tmp_path):
    from eval.score import score
    main(["--output", str(tmp_path)])
    passed, total, n_leads, _, failures = score(tmp_path / "leads.json", ROOT / "eval" / "expected.json")
    assert n_leads >= 15
    assert passed == total, failures
