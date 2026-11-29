"""First-reply drafts (house_rules 2), and a checker that re-reads every draft against the rules.

The drafter and the checker are separate on purpose: if the drafter is ever swapped for a
language model, the checker still decides whether its text may go out.
"""
import re

_LISTING_ID = re.compile(r"\bL\d{3}\b")


def fits(listing, lead):
    if listing["status"] != "available":
        return False
    if listing["locality"] not in lead["localities"]:
        return False
    if lead["bhk"] and listing["bhk"] not in lead["bhk"]:
        return False
    top = lead["budget_max_inr"]
    return top is None or listing["price_lakh"] * 100_000 <= top


def pick_listings(lead, ref, max_listings):
    """The listing they asked about first (if it fits), then their locality order, then cheapest."""
    listings = ref["listings"]
    asked = [listings[i] for i in lead["listings_mentioned"] if i in listings]
    rest = sorted((l for l in listings.values() if l not in asked),
                  key=lambda l: (lead["localities"].index(l["locality"])
                                 if l["locality"] in lead["localities"] else 99,
                                 l["price_lakh"], l["listing_id"]))
    chosen = [l for l in asked + rest if fits(l, lead)][:max_listings]
    unavailable = [l for l in asked if l["status"] != "available"]
    return chosen, unavailable


def _price(listing):
    return f"₹{listing['price_lakh']} lakh"


def _line(listing):
    return (f"- {listing['listing_id']}: {listing['bhk']} BHK in {listing['locality']}, "
            f"{listing['carpet_sqft']} sq ft, {_price(listing)}, possession {listing['possession']}")


def draft_reply(lead, agent, chosen, unavailable, company):
    first = (lead["name"] or "").split()[0] if lead["name"] else None
    lines = [f"Hi {first}," if first else "Hello,", "",
             f"Thank you for your enquiry with {company}."]
    for l in unavailable:
        lines.append(f"{l['listing_id']} is not available at the moment.")
    if chosen:
        lines.append("Here are homes that match what you asked for:")
        lines += [_line(l) for l in chosen]
    else:
        lines.append("We will share options that match what you are looking for soon.")
    if lead["budget_max_inr"] is None:
        lines.append("What budget do you have in mind?")
    if not lead["bhk"]:
        lines.append("How many bedrooms (BHK) are you looking for?")
    lines += ["", f"{agent['first_name']}, {company}"]
    return "\n".join(lines)


def check_reply(text, lead, agent, chosen, unavailable, config, ref):
    """Returns a list of problems. Empty means the draft may go out."""
    problems = []
    low = text.lower()
    for phrase in config["banned_phrases"]:
        if re.search(r"(?<!\w)" + re.escape(phrase.lower()) + r"(?!\w)", low):
            problems.append(f"uses a banned phrase '{phrase}'")
    for word in ("sold", "hold"):
        if re.search(rf"\b{word}\b", low):
            problems.append(f"says '{word}', which hints at other buyers")
    allowed = {l["listing_id"] for l in chosen} | {l["listing_id"] for l in unavailable}
    for lid in set(_LISTING_ID.findall(text)):
        if lid not in allowed:
            problems.append(f"names {lid}, which was not picked")
    if len(chosen) > config["reply"]["max_listings"]:
        problems.append("suggests too many listings")
    for l in chosen:
        sheet = ref["listings"].get(l["listing_id"])
        if sheet is None or not fits(sheet, lead):
            problems.append(f"{l['listing_id']} does not fit this lead")
        elif _line(sheet) not in text:
            problems.append(f"{l['listing_id']} is not quoted exactly as on the sheet")
    if not text.rstrip().endswith(f"{agent['first_name']}, {config['reply']['company']}"):
        problems.append("is not signed by the assigned agent")
    if lead["budget_max_inr"] is None and low.count("what budget") != 1:
        problems.append("must ask for the budget exactly once")
    return problems
