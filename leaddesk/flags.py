"""Flags: should a bot reply at all? (house_rules section 3)

Each check only ever ADDS a flag. Nothing here can clear one, so a later step
(or a language model, if one is added) cannot talk a lead out of review or escalation.
"""
import re


def _has_any(text, words):
    """Whole-word, case-insensitive match. Returns the first word found, or None."""
    for word in words:
        if re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.I):
            return word
    return None


def apply_flags(lead, config, ref):
    text = lead["_text"]
    kw = config["keywords"]
    lead.setdefault("opt_out", False)
    lead.setdefault("escalate_to_human", False)

    word = _has_any(text, kw["opt_out"])
    if word:
        lead["opt_out"] = True
        lead["data_notes"].append(f"opt-out: lead wrote '{word}'")

    word = _has_any(text, kw["escalate"])
    if word:
        lead["escalate_to_human"] = True
        lead["review_reasons"].append(f"needs a person: mentions '{word}'")

    word = _has_any(text, kw["spam"])
    if word:
        lead["review_reasons"].append(f"looks like spam: '{word}'")

    word = _has_any(f"{lead['name'] or ''}\n{text}", kw["test"])
    if word:
        lead["review_reasons"].append(f"looks like a test entry: '{word}'")

    for listing_id in lead["listings_mentioned"]:
        if listing_id not in ref["listings"]:
            lead["review_reasons"].append(f"mentions listing {listing_id}, which is not on our sheet")

    _check_agent_followups(lead, config, ref)
    return lead


def _check_agent_followups(lead, config, ref):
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
