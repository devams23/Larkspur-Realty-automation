"""The steps in order. The order is a house rule, so it lives here, not in config.

  read -> clean -> sort by arrival -> flags -> duplicates -> route -> reply decision -> schedule
"""
import json
import logging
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

log = logging.getLogger(__name__)

OUTPUT_FIELDS = [
    "lead_id", "source_portal", "received_at", "name", "phone_e164", "email",
    "budget_min_inr", "budget_max_inr", "bhk", "localities", "listings_mentioned",
    "duplicate_of", "needs_review", "review_reasons", "escalate_to_human", "opt_out",
    "assigned_agent_id", "listings_suggested", "reply_draft", "reply_send_at", "followups",
    "data_notes", "source_file", "source_position",
]


def arrival_key(lead):
    """Sort key that puts leads in the order they arrived, across all sources.

    Takes: one cleaned lead.
    Returns: a tuple to sort by. A lead with no usable time sorts last.
    """
    dt = lead["_received_dt"]
    return (dt is None, dt.replace(tzinfo=None) if dt else datetime.max,
            lead["source_portal"], lead["source_position"])


def prepare(config, input_dir):
    """Steps 1-5: read every source, clean each lead, sort by arrival, add flags, find duplicates.

    Takes: the loaded config and the folder with the lead files.
    Returns: (leads, ref, problems). ref holds the listings, agents and follow-up sheet;
             problems lists files or rows that could not be read. One bad file or row never stops the run.
    """
    ref = load_reference(config, input_dir)
    log.info("step 1/7 reference: %d listings, %d agents, %d follow-up rows",
             len(ref["listings"]), len(ref["agents"]), len(ref["followups"]))

    sources, problems = find_sources(config, input_dir)
    log.info("step 2/7 read + clean: %d lead sources found", len(sources))
    leads = []
    for src in sources:
        try:
            raws = read_source(src, config)
        except (SourceError, ValueError, UnicodeDecodeError) as exc:
            log.error("source %s could not be read, skipped: %s", src["file"], exc)
            problems.append(f"{src['file']}: could not read ({exc})")
            continue
        cleaned = 0
        for raw in raws:
            try:
                leads.append(normalize(raw, config, src))
                cleaned += 1
            except Exception as exc:            # one bad row never stops the run
                log.error("%s could not be cleaned, skipped: %r", raw.lead_id, exc)
                problems.append(f"{raw.lead_id}: could not clean ({exc!r})")
        log.info("  source %s (%s): %d records read, %d cleaned", src["letter"], src["file"], len(raws), cleaned)

    leads.sort(key=arrival_key)
    log.info("step 3/7 sorted %d leads by arrival (leads with no usable date go last)", len(leads))

    log.info("step 4/7 flags: opt-out, escalation, spam, test, unknown listing, agent already working it")
    for lead in leads:
        apply_flags(lead, config, ref)

    log.info("step 5/7 duplicates")
    find_duplicates(leads)
    return leads, ref, problems


def decide_replies(leads, config, ref):
    """Step 7: draft and schedule a reply, but only for a clean, new, routed lead.

    Whether a bot may reply is decided BEFORE any listing is picked. Every draft then goes
    through check_reply; a draft that fails is dropped and the lead goes to review instead.
    Takes: the routed leads, the config and the reference sheets.
    Returns: nothing. Fills listings_suggested, reply_draft, reply_send_at and followups on each lead.
    """
    log.info("step 7/7 replies: draft, check, schedule")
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
            log.warning("%s draft FAILED its check, sent to review: %s", lead["lead_id"], "; ".join(problems))
            lead["review_reasons"].append("reply failed its check: " + "; ".join(problems))
            continue
        send = reply_time(lead["_received_dt"], rc)
        lead.update(listings_suggested=[l["listing_id"] for l in chosen], reply_draft=text,
                    reply_send_at=send.isoformat(),
                    followups=[t.isoformat() for t in followup_times(send, config["followups"])])
        log.debug("%s draft passed its check, %d listing(s)", lead["lead_id"], len(chosen))


def outcome(lead):
    """One short line saying what happened to a lead, for the log.

    Takes: a finished lead.
    Returns: text such as "REPLY by A01 at 2026-11-23T09:17 [L101]" or "REVIEW (A03): <reason>".
    """
    agent = lead["assigned_agent_id"] or "no agent"
    if lead["opt_out"]:
        return "OPT-OUT: no agent, no message, ever"
    if lead["escalate_to_human"]:
        return f"ESCALATE ({agent}): {lead['review_reasons'][0]}"
    if lead["duplicate_of"] and not lead["review_reasons"]:
        return f"DUPLICATE of {lead['duplicate_of']} ({agent}), no message"
    if lead["review_reasons"]:
        return f"REVIEW ({agent}): {'; '.join(lead['review_reasons'])}"
    return f"REPLY by {agent} at {lead['reply_send_at'][:16]} {lead['listings_suggested']}"


def run(config, input_dir):
    """Run every step on one input folder.

    Takes: the loaded config and the folder with the lead files.
    Returns: (leads ready to write, problems, new leads per agent).
    """
    leads, ref, problems = prepare(config, input_dir)
    log.info("step 6/7 routing: first locality, skip leave, cap %d, lowest id",
             config["routing"]["max_new_leads_per_agent"])
    load = route(leads, config, ref)
    decide_replies(leads, config, ref)
    log.info("outcome per lead, in arrival order:")
    out = []
    for lead in leads:
        lead["needs_review"] = bool(lead["review_reasons"])
        log.info("  %-11s %s", lead["lead_id"], outcome(lead))
        out.append({k: lead.get(k) for k in OUTPUT_FIELDS})
    return out, problems, load


def write_json(path, data):
    """Write data as JSON, safely.

    Writes to a temp file first, then swaps it in, so a crash never leaves half a file.
    Takes: the target path and any JSON-able data.
    Returns: nothing.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
