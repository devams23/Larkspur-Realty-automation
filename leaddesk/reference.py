"""Load the reference sheets: listings, agents and the agents' follow-up sheet."""
import csv
from datetime import date
from pathlib import Path

from .normalize import clean_phone


def _rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _day(text):
    return date.fromisoformat(text) if (text or "").strip() else None


def load_reference(config, input_dir):
    files = config["reference_files"]
    d = Path(input_dir)
    listings = {}
    for r in _rows(d / files["listings"]):
        listings[r["listing_id"]] = {**r, "bhk": int(r["bhk"]), "price_lakh": int(r["price_lakh"])}
    agents = []
    for r in _rows(d / files["agents"]):
        agents.append({
            "agent_id": r["agent_id"],
            "name": r["name"],
            "first_name": r["name"].split()[0],
            "territory": [t.strip() for t in r["territory"].split(";") if t.strip()],
            "leave_from": _day(r.get("leave_from")),
            "leave_to": _day(r.get("leave_to")),
        })
    agents.sort(key=lambda a: a["agent_id"])
    followups = []
    for r in _rows(d / files["followups"]):
        followups.append({**r, "phone_e164": clean_phone(r["phone"])[0],
                          "last_contact": _day(r["last_contact"])})
    return {"listings": listings, "agents": agents, "followups": followups}
