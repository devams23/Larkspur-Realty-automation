"""The steps in order. The order is a house rule, so it lives here, not in config.

  read -> clean -> sort by arrival -> flags -> duplicates -> route -> reply decision -> schedule
"""
import json
import os
from datetime import datetime
from pathlib import Path

from .dedupe import find_duplicates
from .flags import apply_flags
from .normalize import normalize
from .readers import find_sources, read_source, SourceError
from .reference import load_reference
from .replies import check_reply, draft_reply, pick_listings
from .routing import route
from .schedule import followup_times, reply_time

OUTPUT_FIELDS = [
    "lead_id", "source_portal", "received_at", "name", "phone_e164", "email",
    "budget_min_inr", "budget_max_inr", "bhk", "localities", "listings_mentioned",
    "duplicate_of", "needs_review", "review_reasons", "escalate_to_human", "opt_out",
    "assigned_agent_id", "listings_suggested", "reply_draft", "reply_send_at", "followups",
    "data_notes", "source_file", "source_position",
]


def arrival_key(lead):
    """Arrival order across all sources. A lead with no usable time goes last."""
    dt = lead["_received_dt"]
    return (dt is None, dt.replace(tzinfo=None) if dt else datetime.max,
            lead["source_portal"], lead["source_position"])


def prepare(config, input_dir):
    """Read, clean, sort by arrival, flag and find duplicates. Returns (leads, ref, problems)."""
    ref = load_reference(config, input_dir)
    sources, problems = find_sources(config, input_dir)
    leads = []
    for src in sources:
        try:
            raws = read_source(src, config)
        except (SourceError, ValueError, UnicodeDecodeError) as exc:
            problems.append(f"{src['file']}: could not read ({exc})")
            continue
        for raw in raws:
            try:
                leads.append(normalize(raw, config, src))
            except Exception as exc:            # one bad row never stops the run
                problems.append(f"{raw.lead_id}: could not clean ({exc!r})")
    leads.sort(key=arrival_key)
    for lead in leads:
        apply_flags(lead, config, ref)
    find_duplicates(leads)
    return leads, ref, problems


def decide_replies(leads, config, ref):
    """A bot may reply only to a clean, new, routed lead. That check comes BEFORE any listing is picked."""
    agents = {a["agent_id"]: a for a in ref["agents"]}
    rc = config["reply"]
    for lead in leads:
        lead.update(listings_suggested=[], reply_draft=None, reply_send_at=None, followups=[])
        agent = agents.get(lead["assigned_agent_id"])
        if (lead["opt_out"] or lead["escalate_to_human"] or lead["duplicate_of"]
                or lead["review_reasons"] or agent is None or lead["_received_dt"] is None):
            continue
        chosen, unavailable = pick_listings(lead, ref, rc["max_listings"])
        text = draft_reply(lead, agent, chosen, unavailable, rc["company"])
        problems = check_reply(text, lead, agent, chosen, unavailable, config, ref)
        if problems:
            lead["review_reasons"].append("reply failed its check: " + "; ".join(problems))
            continue
        send = reply_time(lead["_received_dt"], rc)
        lead.update(listings_suggested=[l["listing_id"] for l in chosen], reply_draft=text,
                    reply_send_at=send.isoformat(),
                    followups=[t.isoformat() for t in followup_times(send, config["followups"])])


def run(config, input_dir):
    leads, ref, problems = prepare(config, input_dir)
    load = route(leads, config, ref)
    decide_replies(leads, config, ref)
    out = []
    for lead in leads:
        lead["needs_review"] = bool(lead["review_reasons"])
        out.append({k: lead.get(k) for k in OUTPUT_FIELDS})
    return out, problems, load


def write_json(path, data):
    """Write to a temp file, then swap it in, so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
