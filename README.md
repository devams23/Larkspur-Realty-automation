# Lead desk

Reads every lead source in `pack/`, cleans each lead into one schema, merges repeat people,
flags what a bot must not answer, routes leads to agents by the house rules, drafts the first
reply and schedules two follow-ups. **Nothing is sent**: everything lands in `results/leads.json`.

Runs on rules alone. No API key, no network, no database.

## Run it

```bash
# Docker (needs Docker Desktop running)
docker compose up --build          # runs the pipeline, then the scorer

# or plain Python 3.12+
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m leaddesk                     # writes results/leads.json + results/run_log.json
.venv/bin/python eval/score.py                   # 145/145 expected checks + house rules on all 30 leads
.venv/bin/python -m pytest                       # 75 tests
```

Options: `python -m leaddesk --input other_pack --output other_results --config my.yaml`.

**What it is doing** is logged to the screen and to `results/run.log`: every step, every flag,
duplicate and routing exception, and one line per lead saying what happened to it
(`REPLY by A01 at ...`, `REVIEW (A03): ...`, `ESCALATE`, `OPT-OUT`, `DUPLICATE of ...`).
`--log-level DEBUG` adds the per-lead detail: each cleaned value and every agent assignment.
Running twice on the same input gives byte-identical files (there is a test for this).

## Adding a new source

Drop the file into `pack/`. Nothing else is needed if its headers are close to ones we know:

- **Format** is detected from the file: comma/semicolon/tab/pipe CSV, JSON, JSONL, or a text
  file of blocks split by a separator line.
- **Meaning** comes from header synonyms in `config.yaml` (`Mobile`, `Phone No`, `contact.phone`
  all become `phone`). Nested JSON keys are joined with dots.
- **Letter**: from `config.yaml`, else from a name like `portal_e_homehunt.csv`, else the next free
  letter, with a warning in the run log.
- A header we do not recognise is **kept** in the lead's `data_notes`, never silently dropped.
  To map it, add it to `fields:` or add `columns: {"Exact Header": phone}` under that source.
- A file that cannot be read is logged in `run_log.json`. The other sources still run.

## Architecture

```
pack/*  ─► readers ─► normalize ─► sort by arrival ─► flags ─► duplicates ─► route ─► reply ─► leads.json
           format +    clean value                    opt-out    earliest     leave,   pick, draft,
           synonyms    or None + reason               escalate   lead wins    cap 5,   CHECK, schedule
                                                      spam/test               lowest id
```

| Module | Job |
|---|---|
| `leaddesk/readers.py` | Two layers: *format* (CSV/JSON/JSONL/text blocks) and *meaning* (header → field via config). |
| `leaddesk/normalize.py` | Phone to E.164, email, name without titles, budget in rupees (lakh/crore, ranges, "up to"), BHK, localities with aliases, date in IST. Bad value → `None` + a reason. |
| `leaddesk/flags.py` | Opt-out, escalation, spam, test entries, unknown listing ids, an agent already working the number. Flags are only ever **added**. |
| `leaddesk/dedupe.py` | Same phone or email + a fitting name → `duplicate_of` the earliest lead. Shared number, different names → both to review. |
| `leaddesk/routing.py` | Replay in arrival order: first locality, skip agents on leave, 5 new leads per agent, lowest id. |
| `leaddesk/replies.py` | Picks listings, fills a template, then a **separate checker** re-reads the draft. A draft that fails goes to review instead. |
| `leaddesk/schedule.py` | Reply at arrival + 5 min within 08:00–21:00 (night → 08:00), follow-ups day +3 and +7 at 10:00. |
| `leaddesk/pipeline.py` | The step order. It lives in code on purpose: config cannot reorder or switch off a rule. |
| `config.yaml` | Values only: files, synonyms, localities, keywords, times, caps. |

Decisions on unclear rules are in [DECISIONS.md](DECISIONS.md).

## Rules vs a model

**Every step is rules.** I tried the "the inbox is free text, so we need an LLM" idea against
the data and it did not hold: the domain is closed (7 localities, ~25 listing ids, a small set
of intents), so regexes and a dictionary extract it, including the Hinglish message m5.
When a rule cannot read something it leaves the field empty and says why. It never guesses.

Where a model *would* help, and how it would be allowed in:

| Step | Model? | Guard rail |
|---|---|---|
| Reading files, cleaning, routing, scheduling | Never | Deterministic and testable. |
| Spotting intent in messy text (a complaint worded without keywords) | Optional, later | May only **add** a flag. It can never clear one. |
| Wording the reply more warmly | Optional, later | The checker in `replies.py` still validates every listing, price, signature and banned phrase. |

Not built today. The hooks are the "flags only add" design and the drafter/checker split.

## Cost per 1,000 leads

| Path | Cost | Measured |
|---|---|---|
| Rules only (today) | **$0** in API fees; ~0.2 s of CPU | 1,002 synthetic leads in 0.19 s on a laptop |
| With a model on every lead (Claude Haiku 5.5, ~600 in + 150 out tokens) | **≈ $0.14** | estimate: 0.6M × $0.10 + 0.15M × $0.50 |
| Model only on the inbox-style leads (~20%) | **≈ $0.03** | estimate |

`run_log.json` records `model_calls` and `cost_usd` on every run (both 0 today).

## What fails, and what happens then

| Failure | What it does |
|---|---|
| A file that is not CSV/JSON/JSONL/blocks, or is corrupt | Logged in `run_log.json`, other sources run. |
| A header with no synonym | Kept in `data_notes`. The field it should have filled is empty, so the lead may go to review. |
| A date that does not exist (31/02) | `received_at` empty, review, replayed last. |
| A phone that is not 10 digits, or a bad email | Empty plus a reason. With no usable contact at all → review. |
| Phone and email in each other's columns | Recovered, but review (we do not trust the row). |
| A complaint, or a stop request, worded with **no** keyword we know | **Missed.** This is the main weakness of rules-only. The keyword lists in config are the fix, a model flag is the next step. |
| A new locality spelling | Not matched, so no agent, so no reply. Add it to `localities:` in config. |
| Two people with the same first name sharing one phone | Treated as one person. Rare, accepted. |
| Every agent for a locality is capped or on leave | Review: "no agent free". |
| An escalation that names no locality (m2, m3) | Escalated, but no agent is assigned. A coordinator must pick it up from the escalation list. |
| Running again on only *new* files | Nothing is remembered between runs. Each run reads only what is in `pack/`, so new leads are not matched against earlier runs' leads, the 5-lead cap restarts, and messages already sent are not known. Re-running the same files is safe (same output). A small store of past leads is the next step before daily use. |
| A run that stops halfway | `results/` is written to a temp file and swapped in at the end, so you get the old file or the new one, never half of one. |

## Repo map

`leaddesk/` code · `tests/` pytest · `eval/` expected answers + scorer ([EVAL.md](EVAL.md)) ·
`results/` output · [SCOPE.md](SCOPE.md) for the owner · [RECAP.md](RECAP.md) · [AI_USE.md](AI_USE.md)
