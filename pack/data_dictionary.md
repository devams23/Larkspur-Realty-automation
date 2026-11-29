# Larkspur Realty: how our data looks, and how we want it stored

## The sources
| File | What it is | Things we know about it |
|---|---|---|
| `portal_a_nestfinder.csv` | NestFinder download, comma separated | `Budget (Lakh)` is in lakh. People sometimes type crore there: a value below 5 is a crore figure. `Posted At` is ISO 8601 in IST. |
| `portal_b_plotpoint.csv` | PlotPoint download, **semicolon** separated | Dates are DD/MM/YYYY, times 24-hour IST. Budget is free text (`₹ 80L - 1.2Cr`, `negotiable`). The rows are numbered from 1 and have no id of their own. |
| `portal_c_squarekey.jsonl` | SquareKey, one JSON object per line | `ts` is epoch seconds. `prefs.budget_inr` holds `min` and `max`, either can be null. |
| `portal_d_inbox.txt` | Enquiries forwarded from our own inbox | One block per message, `=== message mN ===`. Time is in the `Date` header. Phone numbers, when given, are in the text. |
| `listings.csv` | Our listings | `status` is `available`, `hold` or `sold`. |
| `agents.csv` | The 8 agents | `territory` is a `;` separated list of localities. |
| `agent_followups.csv` | Leads the agents are already working | Merged from their own sheets. |

New sources will arrive. Give each the next letter (E, F, ...). We will tell you the letter.

## How we want it stored (the output schema is in your assignment)
- **`lead_id`**: `<letter>:<id>`. Use the id the source prints (NestFinder `Lead ID`, SquareKey `id`, inbox `mN`). If the source prints none, use `r<n>` where `n` is the position of the record in the file, starting at 1 (so the first PlotPoint row is `B:r1`).
- **`name`**: as printed, in whatever script, without Mr, Mrs, Ms or Dr. Empty if there is none.
- **`phone_e164`**: `+91` and ten digits. Remove spaces, hyphens, a leading 0, a leading 91 or +91. Anything that does not come to ten digits is empty.
- **`email`**: lower case. Empty if it is not a usable address.
- **Budget** in whole rupees. 1 lakh = 100,000. 1 crore = 10,000,000. One figure means `budget_min_inr` and `budget_max_inr` are both that figure ("around 80 lakhs" included). A range gives both ends. "Up to X" or "under X" gives only `budget_max_inr`. "Negotiable", "flexible" or nothing leaves both empty. If a structured field and the free text disagree, believe the structured field.
- **`bhk`**: a list of whole numbers.
- **`localities`**: the names below, in the order the lead gave them.

| We write | Also seen as |
|---|---|
| Baner | Baner Road |
| Aundh | |
| Kothrud | Karve Nagar, Kothrud / Karve Nagar |
| Wakad | |
| Hinjewadi | Hinjawadi, Hinjewadi IT Park |
| Hadapsar | Magarpatta Road |
| Viman Nagar | Vimannagar |

- **`received_at`**: ISO 8601 with `+05:30`. Empty if the source gives a date that does not exist.
