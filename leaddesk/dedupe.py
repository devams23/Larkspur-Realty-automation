"""Duplicates (house_rules section 4).

Same phone OR same email, with a name that fits -> duplicate of the person's EARLIEST lead.
Same phone or email but a name that does not fit -> a shared number (e.g. a broker):
not merged, every lead on it goes to review.
Leads must be passed in arrival order.
"""
import re


def _tokens(name):
    return [t for t in re.split(r"[^\w]+", (name or "").lower()) if t]


def names_fit(a, b):
    """'Dev M' fits 'Dev Malhotra'; 'Sunil (broker)' does not fit 'Meena Pillai'.
    A missing name fits anything (we cannot tell them apart, contact details decide)."""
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
    """Sets duplicate_of on later leads and flags shared numbers. Mutates the leads."""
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
                break
            reason = (f"contact {', '.join(sorted(shared))} is shared by different people "
                      f"({earlier['name']} / {lead['name']})")
            for l in (earlier, lead):
                if reason not in l["review_reasons"]:
                    l["review_reasons"].append(reason)
        if lead["duplicate_of"] is None:
            seen.append(lead)
    return leads
