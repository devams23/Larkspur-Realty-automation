# How I used AI on this assignment

## Tool and setup
- Claude Code (Opus) in the terminal, in a git worktree so its edits stay isolated.
- Context given: the assignment PDF and `pack/`. My standing rule for it: explain in simple words
  with worked examples, so I learn the reasoning, not just the answer. It also had to show me
  every change before committing.

## How we split the work
- **I decided; it challenged.** It read the brief and the pack first and listed the traps,
  but the decisions (rules-only core, plain Python over n8n, which assumptions to take) were mine to make.
- **Expected answers (the scorer's referee) started by hand.** I worked leads myself first
  (NF-1002, NF-1006, SK-7704/05, m5), then let it draft the rest for me to check,
  because if the AI writes the answers *and* the code, the scorer only checks the AI against itself.
  Each expected lead records who wrote it (`_by`).
- **Config holds values, code holds rules.** I asked for a YAML config for timings and limits.
  We agreed that word lists, times and file mappings go in `config.yaml`,
  but the step order (for example "decide whether a bot may reply before picking listings") stays in code,
  so nobody can switch off a house rule by editing a file.

## Prompts and moments that mattered
- *"I think we are not answering their actual question"* (NF-1002 asks about L112, which is sold).
  This became a rule: answer from our own data. Say "not available at the moment",
  never "sold" or "on hold", because both imply other buyers, which the house rules forbid.
- *"Is the LLM mandatory?"* No. The brief requires a no-API-key path,
  and the free text turned out to be a closed domain (7 localities, known listing ids, keyword intents),
  so regexes and a dictionary handle it and fail safe to review.

## What went wrong, and how it was caught
1. **My own expected answers (caught by the AI).** I wrote `duplicate_of: B:r2` for NF-1006 (it is B:r1),
   and suggested listings for the broker leads SK-7704/05 (they must go to review, no reply).
   It caught both. The lesson: decide *whether* a bot may reply before choosing listings.
2. **Library versions from memory (AI mistake, caught by me).** It pinned PyYAML 6.0.2 / pytest 8.3.4.
   6.0.2 had no build for Python 3.14 and failed to install.
   When I asked "is this the latest?", it checked the package index (6.0.4 / 9.2.0) and upgraded.
3. **A wrong test expectation.** A reader test expected a new file to get letter E,
   but files get letters in name order, so it was F. The code was right and the test was wrong.
   Caught by running the tests.
4. **A gap found by a test.** The "no column is silently dropped" test failed on SquareKey SK-7703,
   whose whole `budget_inr` is `null`. It was added to the field map rather than ignored.
5. **A config typo that broke loading.** It put the spam phrase `rank #1` in `config.yaml` unquoted;
   in YAML a space then `#` starts a comment, so the whole file failed to parse. Caught on the first run.
   Fixed by quoting it. Lesson for anyone editing the config: quote phrases with `#` or `:` in them.
6. **A perfect first score was treated as suspicious, not as success.** 145/145 on the first full run
   could just mean the code and the answers share a blind spot. So I read every draft and the
   6 leads that are not scored by eye before trusting it (e.g. NF-1002 really says "L112 is not available
   at the moment" and offers L108). Later I went further: I broke the config on purpose to see
   whether the scorer fails, and added house-rule checks that need no expected answers (EVAL.md).
7. **A doc that overstated the work.** The first EVAL.md said all 24 expected answers were worked
   out by hand. The `_by` labels showed 19 were AI-drafted and checked by me. Caught in a final
   review of the docs against the data; EVAL.md now says it plainly.
8. **"Byte-identical runs" was only true on one machine.** Results committed from Windows had CRLF
   line endings, so a run on Linux showed every line as changed. Caught by `git status` after a
   clean run; the writer now always writes `\n`.

## Facts checked, not recalled
- **Model prices for the cost estimate** came from Anthropic's current pricing reference
  (Haiku 5.5: $0.10 / $0.50 per million input/output tokens), not from the AI's memory.
  Item 2 showed that remembered versions go stale. Prices go stale too.
- **The "0.2 s per 1,000 leads" figure is measured**: a script copied the pack, grew it to 1,002 leads
  and timed a full run. It is not a guess.

## Design choices worth noting
- **Flags can only be added, never removed.** Each check (opt-out, escalation, spam, test entry,
  unknown listing, an agent already working the number) only appends a reason.
  So if a model is ever added, it can make a lead *more* careful, never talk it out of review.
- **Keywords match whole words.** "stop" matches "please stop", not "bus stops".
- **Names "fit" by first name, plus a surname prefix.** "Dev M" fits "Dev Malhotra"; "Sunil (broker)"
  does not fit "Meena Pillai", so the shared broker number sends both to review instead of merging them.
