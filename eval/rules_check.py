"""Check every lead in results/leads.json against pack/house_rules.md, with no expected answers.

It reads the pack's CSVs itself and does not import leaddesk/, so it cannot share the pipeline's bugs.

  python eval/rules_check.py [results/leads.json] [pack]
Exit code 1 if any rule is broken.
"""
import csv
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BANNED = ["discount", "negotiable", "final price", "best price", "guarantee", "guaranteed",
          "promise", "other buyers", "someone else", "sold", "on hold"]
CAP = 5


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def day(text):
    return date.fromisoformat(text) if text else None


def load_pack(pack):
    listings = {r["listing_id"]: {**r, "bhk": int(r["bhk"]), "price_lakh": float(r["price_lakh"])}
                for r in read_csv(pack / "listings.csv")}
    agents = {r["agent_id"]: {"first": r["name"].split()[0],
                              "territory": [t.strip() for t in r["territory"].split(";")],
                              "leave": (day(r["leave_from"]), day(r["leave_to"]) or day(r["leave_from"]))}
              for r in read_csv(pack / "agents.csv")}
    followups = [{"phone": "+91" + re.sub(r"\D", "", r["phone"])[-10:], "agent": r["agent_id"],
                  "last": day(r["last_contact"])}
                 for r in read_csv(pack / "agent_followups.csv")]
    return listings, agents, followups


def on_leave(agent, d):
    start, end = agent["leave"]
    return d is not None and start is not None and start <= d <= end


def ts(text):
    return datetime.fromisoformat(text) if text else None


def check_format(lead, bad):
    if lead["phone_e164"] is not None and not re.fullmatch(r"\+91\d{10}", lead["phone_e164"]):
        bad("format", f"phone {lead['phone_e164']!r} is not +91 and 10 digits")
    if lead["email"] is not None and lead["email"] != lead["email"].lower():
        bad("format", f"email {lead['email']!r} is not lower case")
    for t in [lead["received_at"], lead["reply_send_at"], *lead["followups"]]:
        if t is not None and not t.endswith("+05:30"):
            bad("format", f"time {t} is not in IST (+05:30)")
    if bool(lead["review_reasons"]) != lead["needs_review"]:
        bad("format", "needs_review and review_reasons disagree")


def check_silence(lead, bad):
    silent = lead["opt_out"] or lead["escalate_to_human"] or lead["needs_review"] or lead["duplicate_of"]
    if silent:
        if lead["reply_draft"] or lead["reply_send_at"] or lead["followups"]:
            bad("silence", "a lead that must get no message has a draft, send time or follow-up")
    elif not lead["reply_draft"]:
        bad("silence", "a clean lead has no draft and no reason why")
    if lead["opt_out"] and lead["assigned_agent_id"]:
        bad("silence", "an opted-out lead has an agent")


def check_timing(lead, bad):
    sent, got = ts(lead["reply_send_at"]), ts(lead["received_at"])
    if sent is None:
        return
    if not time(8) <= sent.time() < time(21):
        bad("timing", f"reply at {sent.time()} is outside 08:00-21:00")
    if got is not None:
        if time(8) <= got.time() < time(21):
            if not got <= sent <= got + timedelta(minutes=60):
                bad("timing", f"reply at {sent} is not within 60 minutes of {got}")
        else:
            morning = got.date() + timedelta(days=0 if got.time() < time(8) else 1)
            if not (sent.date() == morning and time(8) <= sent.time() <= time(8, 15)):
                bad("timing", f"night lead answered at {sent}, not 08:00-08:15 on {morning}")
    fus = [ts(f) for f in lead["followups"]]
    want_days = [sent.date() + timedelta(days=3), sent.date() + timedelta(days=7)]
    if [f.date() for f in fus] != want_days:
        bad("timing", f"follow-ups {lead['followups']} are not on {want_days[0]} and {want_days[1]}")
    for f in fus:
        if not time(9) <= f.time() <= time(20):
            bad("timing", f"follow-up at {f.time()} is outside 09:00-20:00")


def check_draft(lead, listings, agents, bad):
    text = lead["reply_draft"]
    if not text:
        return
    low = text.lower()
    for phrase in BANNED:
        if re.search(rf"\b{re.escape(phrase)}\b", low):
            bad("wording", f"draft says {phrase!r}")
    if lead["name"]:
        if not text.startswith(f"Hi {lead['name'].split()[0]},"):
            bad("wording", "draft does not greet the lead by first name")
    if "None" in text:
        bad("wording", "draft contains 'None'")
    agent = agents.get(lead["assigned_agent_id"])
    last = [line for line in text.splitlines() if line.strip()][-1]
    if agent is None or not last.startswith(agent["first"] + ","):
        bad("wording", f"draft is not signed by the assigned agent ({lead['assigned_agent_id']})")
    asks = "budget" in low and "?" in text
    if asks != (lead["budget_max_inr"] is None):
        bad("wording", "draft asks for the budget when it has one, or does not ask when it is missing")

    named = []
    for line in text.splitlines():
        for lid in re.findall(r"\bL\d+\b", line):
            if lid not in listings:
                bad("listings", f"draft names {lid}, which is not on the sheet")
                continue
            l = listings[lid]
            if "not available at the moment" in line:
                if l["status"] == "available":
                    bad("listings", f"draft says {lid} is not available, but it is")
                continue
            named.append(lid)
            if l["status"] != "available":
                bad("listings", f"draft offers {lid}, which is {l['status']}")
            if l["locality"] not in lead["localities"]:
                bad("listings", f"{lid} is in {l['locality']}, not an asked locality")
            if lead["bhk"] and l["bhk"] not in lead["bhk"]:
                bad("listings", f"{lid} is {l['bhk']} BHK, lead asked for {lead['bhk']}")
            if lead["budget_max_inr"] is not None and l["price_lakh"] * 100_000 > lead["budget_max_inr"]:
                bad("listings", f"{lid} at {l['price_lakh']:g} lakh is over the top budget")
            for price in re.findall(r"₹\s*([\d.]+)\s*lakh", line):
                if float(price) != l["price_lakh"]:
                    bad("listings", f"draft quotes ₹{price} lakh for {lid}, sheet says {l['price_lakh']:g}")
    if len(set(named)) > 3:
        bad("listings", f"draft offers {len(set(named))} listings, more than 3")


def check_routing(leads, agents, bad_for):
    order = sorted(range(len(leads)), key=lambda i: (leads[i]["received_at"] is None,
                                                     leads[i]["received_at"] or "", i))
    taken = Counter()
    for i in order:
        lead = leads[i]
        bad = bad_for(lead)
        aid, d = lead["assigned_agent_id"], (ts(lead["received_at"]) or None)
        d = d.date() if d else None
        if lead["duplicate_of"] or lead["opt_out"]:
            continue
        if not lead["localities"]:
            if aid:
                bad("routing", "a lead with no locality has an agent")
            continue
        first = lead["localities"][0]
        free = [a for a in sorted(agents) if first in agents[a]["territory"]
                and not on_leave(agents[a], d) and taken[a] < CAP]
        if aid is None:
            if free:
                bad("routing", f"no agent, but {free[0]} was free for {first}")
            continue
        if aid not in agents:
            bad("routing", f"unknown agent {aid}")
            continue
        if first not in agents[aid]["territory"]:
            bad("routing", f"{aid} does not cover {first}")
        if on_leave(agents[aid], d):
            bad("routing", f"{aid} is on leave on {d}")
        if taken[aid] >= CAP:
            bad("routing", f"{aid} already has {CAP} new leads")
        elif free and free[0] != aid:
            bad("routing", f"{free[0]} has a lower id and was free, but {aid} got it")
        taken[aid] += 1


def check_duplicates(leads, by_id, bad_for):
    for lead in leads:
        orig_id = lead["duplicate_of"]
        if not orig_id:
            continue
        bad = bad_for(lead)
        orig = by_id.get(orig_id)
        if orig is None:
            bad("duplicates", f"duplicate_of {orig_id} is not a lead")
            continue
        if orig["duplicate_of"]:
            bad("duplicates", f"{orig_id} is itself a duplicate; point to the earliest lead")
        same = ((lead["phone_e164"] and lead["phone_e164"] == orig["phone_e164"])
                or (lead["email"] and lead["email"] == orig["email"]))
        if not same:
            bad("duplicates", f"shares no phone or email with {orig_id}")
        if orig["received_at"] and lead["received_at"] and orig["received_at"] > lead["received_at"]:
            bad("duplicates", f"{orig_id} arrived later than this lead")
        if lead["assigned_agent_id"] != orig["assigned_agent_id"]:
            bad("duplicates", f"agent {lead['assigned_agent_id']} differs from {orig_id}'s agent")


def check_followup_conflict(lead, followups, bad):
    got = ts(lead["received_at"])
    if got is None or not lead["phone_e164"] or lead["opt_out"] or lead["duplicate_of"]:
        return
    for f in followups:
        if f["phone"] == lead["phone_e164"] and got.date() - timedelta(days=7) <= f["last"] <= got.date():
            if not lead["needs_review"] or not any(f["agent"] in r for r in lead["review_reasons"]):
                bad("conflict", f"{f['agent']} contacted this number on {f['last']}; must be review naming them")


def run(results_path, pack):
    leads = json.loads(Path(results_path).read_text(encoding="utf-8"))
    listings, agents, followups = load_pack(Path(pack))
    by_id = {l["lead_id"]: l for l in leads}
    broken = []

    def bad_for(lead):
        return lambda rule, msg: broken.append((rule, lead["lead_id"], msg))

    for lead in leads:
        bad = bad_for(lead)
        check_format(lead, bad)
        check_silence(lead, bad)
        check_timing(lead, bad)
        check_draft(lead, listings, agents, bad)
        check_followup_conflict(lead, followups, bad)
    check_routing(leads, agents, bad_for)
    check_duplicates(leads, by_id, bad_for)
    return len(leads), broken


def report(results_path, pack):
    n, broken = run(results_path, pack)
    for rule, lid, msg in broken:
        print(f"RULE {rule:10} {lid:12} {msg}")
    print(f"\nhouse rules: {n} leads checked, {len(broken)} broken")
    return not broken


if __name__ == "__main__":
    results = sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "leads.json"
    pack = sys.argv[2] if len(sys.argv) > 2 else ROOT / "pack"
    sys.exit(0 if report(results, pack) else 1)
