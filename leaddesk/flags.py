"""Flags: should a bot reply at all? (house_rules section 3)

Each check only ever ADDS a flag. Nothing here can clear one, so a later step
(or a language model, if one is added) cannot talk a lead out of review or escalation.
"""
import logging
import re

log = logging.getLogger(__name__)


def _has_any(text, words):
    """Look for any of the words in the text, as whole words, ignoring case.

    Takes: the text and a list of words or phrases.
    Returns: the first word found, or None. "stop" matches "please stop", not "bus stops".
    """
    for word in words:
        if re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.I):
            return word
    return None


def apply_flags(lead, config, ref):
    """Decide whether a bot may answer this lead at all (house_rules section 3).

    Takes: one cleaned lead, the config (keyword lists) and the reference sheets.
    Returns: the same lead, with opt_out / escalate_to_human set and reasons added.
             Flags are only ever added, never removed.
    """
    text = lead["_text"]
    kw = config["keywords"]
    lead.setdefault("opt_out", False)
    lead.setdefault("escalate_to_human", False)

    word = _has_any(text, kw["opt_out"])
    if word:
        lead["opt_out"] = True
        lead["data_notes"].append(f"opt-out: lead wrote '{word}'")
        log.info("  %s opt-out: wrote '%s'", lead["lead_id"], word)

    word = _has_any(text, kw["escalate"])
    if word:
        lead["escalate_to_human"] = True
        lead["review_reasons"].append(f"needs a person: mentions '{word}'")
        log.info("  %s escalate: mentions '%s'", lead["lead_id"], word)

    word = _has_any(text, kw["spam"])
    if word:
        lead["review_reasons"].append(f"looks like spam: '{word}'")
        log.info("  %s spam: '%s'", lead["lead_id"], word)

    word = _has_any(f"{lead['name'] or ''}\n{text}", kw["test"])
    if word:
        lead["review_reasons"].append(f"looks like a test entry: '{word}'")
        log.info("  %s test entry: '%s'", lead["lead_id"], word)

    for listing_id in lead["listings_mentioned"]:
        if listing_id not in ref["listings"]:
            lead["review_reasons"].append(f"mentions listing {listing_id}, which is not on our sheet")
            log.info("  %s unknown listing %s", lead["lead_id"], listing_id)

    _check_agent_followups(lead, config, ref)
    return lead


def _check_agent_followups(lead, config, ref):
    """Send the lead to review if an agent touched this phone in the days before it arrived.

    Takes: one lead, the config (window in days) and the reference sheets.
    Returns: nothing. Adds a review reason that names the agent.
    """
    received = lead["_received_dt"]
    if not lead["phone_e164"] or received is None:
        return
    window = config["review"]["followup_conflict_days"]
    for row in ref["followups"]:
        if row["phone_e164"] != lead["phone_e164"] or row["last_contact"] is None:
            continue
        days = (received.date() - row["last_contact"]).days
        if 0 <= days <= window:
            lead["review_reasons"].append(
                f"agent {row['agent_id']} is already working this number "
                f"(last contact {row['last_contact']}, '{row['status']}')")
            log.info("  %s already worked by %s (last contact %s)",
                     lead["lead_id"], row["agent_id"], row["last_contact"])
