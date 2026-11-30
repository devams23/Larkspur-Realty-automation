"""Duplicates (house_rules section 4).

Same phone OR same email, with a name that fits -> duplicate of the person's EARLIEST lead.
Same phone or email but a name that does not fit -> a shared number (e.g. a broker):
not merged, every lead on it goes to review.
Leads must be passed in arrival order.
"""
import logging
import re

log = logging.getLogger(__name__)


def _tokens(name):
    """Split a name into lower-case words: "Dev M" -> ["dev", "m"]."""
    return [t for t in re.split(r"[^\w]+", (name or "").lower()) if t]


def names_fit(a, b):
    """Could these two names be the same person?

    Takes: two names (either can be None).
    Returns: True if the first names match and the surnames do not clash.
             'Dev M' fits 'Dev Malhotra'; 'Sunil (broker)' does not fit 'Meena Pillai'.
             A missing name fits anything: the contact details decide.
    """
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return True
    if ta[0] != tb[0]:
        return False
    for x, y in zip(ta[1:2], tb[1:2]):          # compare surnames if both have one
        if not (x.startswith(y) or y.startswith(x)):
            return False
    return True


def find_duplicates(leads):
    """Link each repeat lead to the person's earliest lead, and flag shared numbers.

    Takes: all leads, already in arrival order.
    Returns: the same leads. Sets duplicate_of on repeats; adds a review reason to every
             lead on a phone or email shared by different names (e.g. a broker).
    """
    seen = []                                   # earlier leads that are originals
    for lead in leads:
        lead.setdefault("duplicate_of", None)
        keys = {k for k in (lead["phone_e164"], lead["email"]) if k}
        if not keys:
            continue
        for earlier in seen:
            shared = keys & {k for k in (earlier["phone_e164"], earlier["email"]) if k}
            if not shared:
                continue
            if names_fit(lead["name"], earlier["name"]):
                lead["duplicate_of"] = earlier["lead_id"]
                log.info("  %s duplicate of %s (same %s)", lead["lead_id"], earlier["lead_id"],
                         ", ".join(sorted(shared)))
                break
            reason = (f"contact {', '.join(sorted(shared))} is shared by different people "
                      f"({earlier['name']} / {lead['name']})")
            log.info("  %s and %s share %s but names differ: both to review",
                     earlier["lead_id"], lead["lead_id"], ", ".join(sorted(shared)))
            for l in (earlier, lead):
                if reason not in l["review_reasons"]:
                    l["review_reasons"].append(reason)
        if lead["duplicate_of"] is None:
            seen.append(lead)
    log.info("  %d duplicates found", sum(1 for l in leads if l["duplicate_of"]))
    return leads
