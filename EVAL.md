# How the output is checked

```bash
python -m leaddesk && python eval/score.py
# 145/145 checks passed across 24 expected leads
```

## What is in `eval/expected.json`

24 of the 30 pack leads, worked out **by hand before the code was written**.
Each entry is *partial*: it holds only the fields that lead is meant to test, so one lead can test
a sold listing and another the leave rule without restating everything.

Every entry carries `_why` (the rule it tests) and `_by` (who wrote it): `devam` for leads I worked
myself, `claude draft` for ones the AI drafted and I then checked. The split is on purpose: if the
same AI writes both the answers and the code, the scorer only checks the AI against itself.

Coverage, by the trap each lead tests:

| Trap | Leads |
|---|---|
| Opt-out: no agent, no message, ever | NF-1005 |
| Escalation: loan, agreement, title | NF-1008, m3 (also an unknown listing L131) |
| Test entry, spam | NF-1007, m4 |
| Duplicate across sources goes to the **earliest** lead | NF-1006 and SK-7701 → B:r1, m6 → NF-1001 |
| Duplicate whose agent is now on leave | m6 |
| Broker number shared by different people: review, not merge | SK-7704, SK-7705 |
| Agent already working the number (names the agent) | B:r4 |
| Date that does not exist | B:r5 |
| Phone and email swapped | B:r6 |
| Short phone | SK-7706 |
| Crore typed in a lakh column, "up to" budget, ranges, null budgets | NF-1004, SK-7707, NF-1002, NF-1003 |
| Asks about a sold listing → "not available at the moment" | NF-1002 |
| Nothing fits → no listing named | B:r2 |
| Missing budget → asked once | NF-1003 |
| Night arrival → 08:00 next morning; pre-08:00 → 08:00 same day | NF-1009, m5 |
| The 5-lead cap and the leave rule moving leads to the next agent | m1, m5, B:r5 |
| Hinglish free text, phone only in the body | m1, m5 |

## Special keys

| Key | Passes when |
|---|---|
| `reply_asks_budget` | `true`: the draft asks for the budget. `false`: it does not. |
| `review_reasons_contain` | That text is in one of the review reasons (e.g. `"A03"`). |
| anything else | The output field equals the expected value exactly. |

## Beyond the scorer

`pytest` (58 tests) also checks:
- the reply **checker** catches tampered drafts: a banned phrase, an unpicked listing, a changed
  price, the word "sold", the wrong signature. This is the guard a model would have to pass;
- two runs give byte-identical files;
- a new TSV source and a new JSON source are read with no code change, and a broken file is logged
  while the others run;
- the scheduling edge cases: exactly 21:00, 20:58, 07:55.

## Limits of this eval

- 24 leads from one pack. They test the traps I could see. They cannot show a trap I did not think of.
- The 6 unlisted leads (B:r3, B:r7, B:r8, SK-7702, SK-7703, m2) were read by eye in the run output, not scored.
- Reply **wording** is not scored, only its facts (listings, budget question, sign-off via the checker).
