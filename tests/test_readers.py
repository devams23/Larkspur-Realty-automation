from pathlib import Path

from leaddesk.config import load_config
from leaddesk.readers import read_all, header_key

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config()


def by_id(leads):
    return {lead.lead_id: lead for lead in leads}


def test_reads_every_lead_in_the_pack():
    leads, problems = read_all(CONFIG, ROOT / "pack")
    assert problems == []
    counts = {}
    for lead in leads:
        counts[lead.source] = counts.get(lead.source, 0) + 1
    assert counts == {"A": 9, "B": 8, "C": 7, "D": 6}


def test_lead_ids_follow_the_dictionary():
    leads = by_id(read_all(CONFIG, ROOT / "pack")[0])
    assert {"A:NF-1001", "B:r1", "B:r8", "C:SK-7701", "D:m1", "D:m6"} <= set(leads)


def test_columns_are_mapped_to_our_names():
    leads = by_id(read_all(CONFIG, ROOT / "pack")[0])
    assert leads["A:NF-1004"].fields["budget_lakh"] == "1.1"
    assert leads["B:r1"].fields["budget_text"] == "₹ 70L - 80L"
    assert leads["B:r1"].fields["date"] == "23/11/2026"
    assert leads["C:SK-7702"].fields["localities"] == ["Baner", "Aundh"]
    assert leads["C:SK-7707"].fields["budget_min_inr"] is None
    assert leads["D:m1"].fields["email"] == "vivek.chauhan@example.org"
    assert leads["D:m1"].fields["name"] == "Vivek Chauhan"
    assert "98765 00122" in leads["D:m1"].fields["message"]
    assert leads["D:m4"].fields["name"] == ""   # From has no display name


def test_nothing_is_silently_dropped():
    leads = by_id(read_all(CONFIG, ROOT / "pack")[0])
    # Every column of every pack source is understood.
    assert all(not lead.unmapped for lead in leads.values()), \
        {l.lead_id: l.unmapped for l in leads.values() if l.unmapped}


def test_header_key():
    assert header_key("Budget (Lakh)") == "budget lakh"
    assert header_key("E-mail") == "e mail"
    assert header_key("contact.phone") == "contact.phone"


def test_new_csv_layout_is_read_without_code_changes(tmp_path):
    (tmp_path / "portal_e_homehunt.csv").write_text(
        "Enquiry ID\tFull Name\tMobile Number\tEmail Address\tLocation\tBedrooms\tNotes\tPet\n"
        "HH-1\tAsha Rao\t98765 00999\tasha@example.com\tBaner\t2\tcall me\tdog\n",
        encoding="utf-8")
    leads, problems = read_all(CONFIG, tmp_path)
    assert leads[0].lead_id == "E:HH-1"
    assert leads[0].fields["phone"] == "98765 00999"
    assert leads[0].fields["localities"] == "Baner"
    assert leads[0].unmapped == {"Pet": "dog"}           # unknown column kept, not lost
    assert problems == ["portal_e_homehunt.csv: not in config.yaml, read as source E"]


def test_new_json_layout_and_unreadable_file(tmp_path):
    (tmp_path / "feed.json").write_text(
        '{"leads": [{"contact": {"name": "Ravi", "phone": "9876500998"}, "area": "Wakad"}]}',
        encoding="utf-8")
    (tmp_path / "broken.jsonl").write_text("{not json", encoding="utf-8")
    leads, problems = read_all(CONFIG, tmp_path)
    # Letters go in file-name order: broken.jsonl takes E even though it fails.
    assert [l.lead_id for l in leads] == ["F:r1"]          # no id printed -> r<n>
    assert leads[0].fields["phone"] == "9876500998"
    assert any("broken.jsonl: could not read" in p for p in problems)
