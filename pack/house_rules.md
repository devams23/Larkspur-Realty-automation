# Larkspur Realty: house rules for the lead desk

## 1. When we send
- **First reply:** within 60 minutes of the lead arriving, between 08:00 and 21:00 IST. A lead that arrives from 21:00 to 08:00 gets its first reply between 08:00 and 08:15 the next morning. We send nothing from 21:00 to 08:00.
  - **Follow-ups:** two, if the lead has not answered: 3 days and 7 days after the day of the first reply, any time from 09:00 to 20:00. No more than two. In this exercise assume nobody answers.
- Process the batch as a replay in the order the leads arrived. Do not use the wall clock.

## 2. What a first reply may say
- Greet by first name if we have one. Sign with the assigned agent's first name.
- Suggest up to 3 listings, and only listings that are **available**, in a locality the lead asked for, with a BHK the lead asked for (any BHK if they gave none), at or below their top budget (any price if they gave no budget).
- Quote a price only as written in `listings.csv` (for example "₹84 lakh"). Possession only as written there.
- If nothing fits, say we will share options soon and name no listing.
- If the budget is missing, ask for it. One question per missing item.
- Never say or imply: a discount, "negotiable", "final price", "best price", a promise of any outcome, or anything about other buyers.

## 3. When no message goes out at all
| Case | Mark it | Message |
|---|---|---|
| Complaint from an existing buyer; any legal, title, loan, tax or registration-charge question; anything about a booking amount, agreement or refund | `escalate_to_human` | none |
| The lead says stop, unsubscribe, "remove my number", "do not call" or "do not message" | `opt_out` | none, ever, no follow-ups, no agent |
| Test entry, junk or spam | `needs_review` | none |
| The phone is already in `agent_followups.csv` with a last contact in the 7 days before the lead arrived | `needs_review`, reason names the agent | none |
| The same person again (see 4) | `duplicate_of` | none; the first lead carries the conversation |
| Anything you cannot trust (a date that does not exist, a phone that is too short, columns that are clearly out of place, a number shared by different people) | `needs_review` with a one-line reason | none |

When in doubt a person decides. Keep what you are sure of. Never guess a phone number, an email, a budget or a date: leave it empty and say why.

## 3a. Routing
- Use the **first** locality the lead names. An agent can take it if it is in their territory (`agents.csv`).
- Skip an agent on leave on the day the lead arrived.
- Each agent takes at most 5 new leads in one run, counted in order of arrival.
- Among the agents who can take it, pick the lowest agent id.
- Leads for review and escalation are routed too, so the agent sees them. Opt-outs and leads with no locality get no agent. A duplicate goes to the same agent as the lead it duplicates.

## 4. Duplicates
- The same person arriving again, from any source, is a duplicate of their **earliest** lead. Same phone number, or same email, with a name that fits.
- A number shared by **different** people (a broker sending clients) is not a duplicate. Do not merge them. Mark each for review.
