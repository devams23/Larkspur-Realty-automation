# How the output is checked

```bash
python -m leaddesk && python eval/score.py
# 145/145 checks passed across 24 expected leads
# house rules: 30 leads checked, 0 broken
```

Two checks, on purpose:
- **Expected answers** (`eval/expected.json`): what *should* come out for 24 leads. Catches judgement
  errors (was "loan" seen? was 1.1 read as crore?), but only on leads someone wrote answers for.
- **House-rule checks** (`eval/rules_check.py`): every lead against `house_rules.md`, with no
  expected answers. It reads the pack's CSVs itself and does not import the pipeline, so it cannot
  share its bugs. It works on leads nobody has seen before, such as the ones at the call.

## What is in `eval/expected.json`

24 of the 30 pack leads, with the answers I expect. Each entry is *partial*: it holds only the
fields that lead is meant to test, so one lead can test a sold listing and another the leave rule
without restating everything. Every entry carries `_why` (the rule it tests) and `_by` (who wrote it).

**Who wrote the answers, honestly:** 5 by me, 19 drafted by Claude and checked by me against the
house rules. 3 of my 5 were wrong at first and Claude caught them (see below). This matters: where
the same AI wrote both the answer and the code, a pass can mean they share a blind spot. That is why
the scorer is not the only check (see "Breaking it on purpose" and "Beyond the scorer").

Coverage, by the trap each lead tests:

| Trap | Leads |
|---|---|
| Opt-out: no agent, no message, ever | NF-1005 |
| Escalation: loan, agreement, title | NF-1008, m3 (m3 also names an unknown listing L131) |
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
| Night arrival → 08:00 next morning | NF-1009 |
| The 5-lead cap and the leave rule moving leads to the next agent | m1, m5, B:r5 |
| Phone only in the message body | m1 |
| Hinglish message, email only | m5 |

Special keys: `reply_asks_budget` (the draft does / does not ask for the budget) and
`review_reasons_contain` (that text is in one of the review reasons). Any other key must equal the
output field exactly.

## What it caught

**While building.** The first score was 145/145, so these catches came from writing the answers and
the tests, not from the scorer failing:
- My expected `duplicate_of` for NF-1006 was B:r2; it is B:r1 (same phone, earlier lead).
- I expected listings for the broker leads SK-7704/05; they must go to review with no reply.
  This changed the design: decide *whether* a bot may reply before choosing listings.
- A test that no column is silently dropped failed on SK-7703, whose `budget_inr` is `null`.
- The committed `results/leads.json` had Windows line endings, so a run on Linux showed every
  line as changed even though no value had. The writer now always writes `\n`.

**Breaking it on purpose.** A perfect score proves little unless the checks fail when the code is
wrong. I changed one value in a copy of `config.yaml`, re-ran, and checked:

| Break | Expected answers | House-rule checks |
|---|---|---|
| Agent cap 5 → 6 | 143/145: B:r4, B:r5 wrong agent | 1 broken: A01 over 5 leads |
| Reply delay 5 → 90 min | 136/145: 9 send times | 11 broken: "not within 60 minutes" |
| Follow-ups day 3 → day 2 | 143/145: NF-1001, NF-1009 | 13 broken: every follow-up |
| Night send 08:00 → 07:30 | 144/145: NF-1009 | 2 broken: outside 08:00–21:00 |
| Follow-up conflict window 7 → 1 day | 142/145: B:r4 messaged | 1 broken: A03 named |
| Remove "loan" from escalation words | 142/145: NF-1008 gets a reply | 0: needs reading the message |
| Remove "test" from test words | 142/145: NF-1007 gets a reply | 0: needs reading the message |
| Crore threshold 5 → 1 | 142/145: NF-1004 budget | 0: the wrong budget is applied consistently |
| Max listings 3 → 1 | 143/145: B:r1, m5 | 0: 1 listing is allowed by the rules |
| **Remove "stop" from opt-out words** | **145/145: missed** | **0: missed** |
| **Remove "discount" from banned phrases** | **145/145: missed** | **0: missed** |

The two checks catch different things. Rule checks catch any break in timing, routing or
conflicts, on every lead. Only expected answers catch a lead that was *read* wrongly, because a
rule check cannot know what the buyer meant.

`tests/test_rules_check.py` also edits a copy of the real output by hand (a sold flat offered, a
price changed, "best price" added, the wrong agent signing, a draft for an opted-out lead, a
duplicate pointing at a later lead, ...) and asserts that each rule check fires.

## What it missed

- **"stop" alone is untested.** NF-1005 also says "remove my number", so it is still opted out
  without "stop". No pack lead says only "stop". The output stays right, but by luck.
- **The banned-phrase config is not tested on pack data.** The templates never write "discount",
  so removing it from the config changes nothing. The house-rule check keeps its own banned list
  and flags any draft containing one, so a model writing the wording would still be caught.
- **Rule checks can't see meaning.** A missed "loan", a wrong crore reading or a missed stop
  request breaks no rule they can check. Those rely on the expected answers alone.
- **6 leads are not scored**: B:r3, B:r7, B:r8, SK-7702, SK-7703 and m2. I read them by eye in
  the output. m2 (an angry existing buyer) should have been scored; it is escalated correctly,
  but nothing would fail if it stopped being.
- **Reply wording** is not scored: a draft that ignores "please call after 7" still passes.
- **Questions I did not think of.** 24 leads from one pack test the traps I could see.

## What I would add next

1. Expected answers for the 6 unscored leads, m2 first.
2. Expected leads for "stop" alone, an opt-out worded without a keyword, and a pre-08:00 arrival
   that gets a reply.
3. A small set of leads in a layout the code has never seen. The house-rule checks already run on
   them; expected answers would cover the reading.
4. Run the house-rule checks inside the pipeline as a last gate, so a broken lead is moved to
   review before anyone sees it, instead of only being reported.

## Beyond the scorer

`pytest` (75 tests) also checks:
- the reply **checker** catches tampered drafts: a banned phrase, an unpicked listing, a changed
  price, the word "sold", the wrong signature. This is the guard a model would have to pass;
- two runs give byte-identical files;
- a new TSV source and a new JSON source are read with no code change, and a broken file is logged
  while the others run;
- the scheduling edge cases: exactly 21:00, 20:58, 07:55.
