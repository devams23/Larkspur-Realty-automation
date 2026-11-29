# Decisions and assumptions

Where the rules were unclear, this is what I chose and why. Questions 1–6 were also sent to Agent Space; if they answer differently, I change the code and note it here.

## Asked (building on the default until answered)
1. **Agent cap:** duplicates do not count towards the 5-per-run limit (they are not *new* leads). Review and escalation leads do count, because they are routed.
2. **Duplicate whose agent is on leave:** keep the original agent (the rule says "same agent"), and flag `needs_review` so someone notices.
3. **Impossible date:** `received_at` is empty, and the lead is replayed after all dated leads, routed and counted.
4. **Locality only implied by a listing id:** not inferred. "The first locality the lead names" means named, so no agent.
5. **Swapped columns:** the values are put back in the right fields, but the lead is still `needs_review` with no message, because the row cannot be fully trusted.
6. **Unusable email, valid phone:** the email is left empty with a note, and the lead is not blocked, because we can still reach them.

## Decided without asking
- **First reply time:** arrival + 5 minutes, inside 08:00–21:00. Arrivals from 21:00 to 08:00 get 08:00 the next morning (the same morning if before 08:00).
- **Follow-ups:** 10:00 on day +3 and day +7 after the day of the first reply. Only leads that got a first reply get follow-ups.
- **A lead asks about a specific listing:**
  - available and fits → suggested first, with the price as written;
  - exists but sold or on hold → "not available at the moment" (never "sold" or "on hold", because that says something about other buyers);
  - does not exist → `needs_review`, "mentions unknown listing".
- **Order of suggestions:** the asked-about listing first, then by the lead's locality order, then by price ascending; at most 3.
- **Language:** replies are in English, even to a Hinglish message.
- **Step order is fixed:** whether a bot may reply at all is decided before any listing is chosen.
