from pathlib import Path

import pytest

from leaddesk.config import load_config
from leaddesk.dedupe import names_fit
from leaddesk.flags import _has_any
from leaddesk.pipeline import prepare

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config()


@pytest.fixture(scope="module")
def pack():
    leads, ref, problems = prepare(CONFIG, ROOT / "pack")
    assert problems == []
    return {l["lead_id"]: l for l in leads}, [l["lead_id"] for l in leads]


@pytest.mark.parametrize("a,b,fits", [
    ("Dev M", "Dev Malhotra", True),
    ("Anika Rao", "anika rao", True),
    ("Sunil (broker)", "Meena Pillai", False),
    ("Dev Malhotra", "Dev Sharma", False),
    (None, "Anika Rao", True),
])
def test_names_fit(a, b, fits):
    assert names_fit(a, b) is fits


def test_keywords_match_whole_words_only():
    assert _has_any("please STOP messaging", ["stop"]) == "stop"
    assert _has_any("near the bus stops", ["stop"]) is None      # not a whole word
    assert _has_any("we are testing", ["test"]) is None
    assert _has_any("SEO services", ["seo"]) == "seo"


def test_arrival_order_puts_undated_last(pack):
    leads, order = pack
    assert order[0] == "A:NF-1001"
    assert order[-1] == "B:r5"


def test_duplicates_point_at_earliest_lead(pack):
    leads, _ = pack
    assert leads["A:NF-1006"]["duplicate_of"] == "B:r1"
    assert leads["C:SK-7701"]["duplicate_of"] == "B:r1"
    assert leads["D:m6"]["duplicate_of"] == "A:NF-1001"
    assert leads["B:r2"]["duplicate_of"] is None


def test_shared_broker_number_is_review_not_duplicate(pack):
    leads, _ = pack
    for lid in ("C:SK-7704", "C:SK-7705"):
        assert leads[lid]["duplicate_of"] is None
        assert any("shared by different people" in r for r in leads[lid]["review_reasons"])


def test_opt_out_escalate_spam_test(pack):
    leads, _ = pack
    assert leads["A:NF-1005"]["opt_out"] is True
    for lid in ("A:NF-1008", "D:m2", "D:m3"):
        assert leads[lid]["escalate_to_human"] is True
    assert any("spam" in r for r in leads["D:m4"]["review_reasons"])
    assert any("test" in r for r in leads["A:NF-1007"]["review_reasons"])


def test_agent_followup_conflict_names_the_agent(pack):
    leads, _ = pack
    assert any("A03" in r for r in leads["B:r4"]["review_reasons"])


def test_unknown_listing_goes_to_review(pack):
    leads, _ = pack
    assert any("L131" in r for r in leads["D:m3"]["review_reasons"])


def test_clean_leads_have_no_flags(pack):
    leads, _ = pack
    for lid in ("A:NF-1001", "A:NF-1002", "B:r1", "D:m1", "D:m5", "C:SK-7707"):
        l = leads[lid]
        assert l["review_reasons"] == [], lid
        assert not l["opt_out"] and not l["escalate_to_human"], lid
