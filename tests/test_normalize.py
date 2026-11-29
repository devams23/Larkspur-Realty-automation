from pathlib import Path

import pytest

from leaddesk.config import load_config
from leaddesk.normalize import (clean_phone, clean_email, clean_name, parse_budget_text,
                                parse_lakh_column, find_localities, alias_table, normalize)
from leaddesk.readers import find_sources, read_source

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config()


@pytest.mark.parametrize("raw, expected", [
    ("9876500101", "+919876500101"),
    ("+91 98765 00102", "+919876500102"),
    ("98765-00104", "+919876500104"),
    ("098765 00111", "+919876500111"),
    ("+91-9876500119", "+919876500119"),
    ("919876500101", "+919876500101"),
    ("98765", None),
    ("", None),
])
def test_phone(raw, expected):
    assert clean_phone(raw)[0] == expected


def test_short_phone_says_why():
    assert "10 digits" in clean_phone("98765")[1]


def test_email():
    assert clean_email("Anika.Rao@Example.com")[0] == "anika.rao@example.com"
    assert clean_email("karan.bhatia@example") == (None, "email 'karan.bhatia@example' is not a usable address")


def test_name_titles():
    assert clean_name("Mr. Sanjay Kulkarni", CONFIG["name_titles"]) == "Sanjay Kulkarni"
    assert clean_name("Mrs Lata Menon", CONFIG["name_titles"]) == "Lata Menon"
    assert clean_name("Mridula Shah", CONFIG["name_titles"]) == "Mridula Shah"   # not a title
    assert clean_name("", CONFIG["name_titles"]) is None


@pytest.mark.parametrize("text, expected", [
    ("₹ 80L - 1.2Cr", (8_000_000, 12_000_000, True)),
    ("₹ 70L - 80L", (7_000_000, 8_000_000, True)),
    ("1.2Cr", (12_000_000, 12_000_000, True)),
    ("budget 70-80 lakh", (7_000_000, 8_000_000, True)),
    ("around 80 lakhs", (8_000_000, 8_000_000, True)),
    ("Up to 1.1 crore", (None, 11_000_000, True)),
    ("under 90L", (None, 9_000_000, True)),
    ("negotiable", (None, None, False)),
    ("Call me on 98765 00122, 2 BHK", (None, None, False)),   # phone and BHK are not money
])
def test_budget_text(text, expected):
    assert parse_budget_text(text) == expected


def test_lakh_column():
    assert parse_lakh_column("85", 5) == (8_500_000, 8_500_000, True)
    assert parse_lakh_column("60-75", 5) == (6_000_000, 7_500_000, True)
    assert parse_lakh_column("1.1", 5) == (11_000_000, 11_000_000, True)   # crore typed in lakh
    assert parse_lakh_column("", 5) == (None, None, False)


def test_localities_keep_order_and_aliases():
    table = alias_table(CONFIG["localities"])
    assert find_localities("Kothrud / Karve Nagar", table) == ["Kothrud"]
    assert find_localities("Hinjawadi; Baner Road", table) == ["Hinjewadi", "Baner"]
    assert find_localities("mujhe Kothrud mein 2 BHK", table) == ["Kothrud"]


def all_pack_leads():
    sources, _ = find_sources(CONFIG, ROOT / "pack")
    out = {}
    for src in sources:
        for raw in read_source(src, CONFIG):
            out[raw.lead_id] = normalize(raw, CONFIG, src)
    return out


def test_pack_leads_clean_as_expected():
    leads = all_pack_leads()
    assert leads["B:r1"]["received_at"] == "2026-11-23T09:40:00+05:30"
    assert leads["C:SK-7701"]["received_at"] == "2026-11-25T09:00:00+05:30"
    assert leads["D:m1"]["received_at"] == "2026-11-24T20:30:00+05:30"
    assert leads["D:m1"]["phone_e164"] == "+919876500122"
    assert (leads["D:m5"]["budget_min_inr"], leads["D:m5"]["budget_max_inr"]) == (7_000_000, 8_000_000)
    assert leads["D:m5"]["localities"] == ["Kothrud"] and leads["D:m5"]["bhk"] == [2]
    assert leads["C:SK-7707"]["budget_min_inr"] is None
    assert leads["C:SK-7703"]["budget_max_inr"] is None
    assert leads["B:r3"]["budget_max_inr"] is None                       # "negotiable"
    assert leads["D:m3"]["listings_mentioned"] == ["L131"]


def test_untrusted_values_are_empty_with_a_reason():
    leads = all_pack_leads()
    r5 = leads["B:r5"]
    assert r5["received_at"] is None and any("31/02/2026" in r for r in r5["review_reasons"])
    r6 = leads["B:r6"]
    assert r6["phone_e164"] == "+919876500115" and r6["email"] == "sunita.reddy@example.com"
    assert any("swapped" in r for r in r6["review_reasons"])
    assert leads["C:SK-7706"]["phone_e164"] is None and leads["C:SK-7706"]["review_reasons"]
    nf4 = leads["A:NF-1004"]
    assert nf4["email"] is None and nf4["review_reasons"] == [] and nf4["data_notes"]
