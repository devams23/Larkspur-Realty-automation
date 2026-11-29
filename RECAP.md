# Recap

1. Built a rules-only Python pipeline: 4 messy sources → 30 clean leads → routed, flagged, drafted and scheduled in `results/leads.json`. No API key.
2. Decided *whether* a bot may reply before choosing listings. That one ordering handles every trap (stop, escalation, duplicate, broker, conflict).
3. New layouts need no code: format is sniffed, headers map via config synonyms, unknown columns are kept and reported.
4. Measured: 145/145 hand-written checks, 58 tests, idempotent runs, $0 per 1,000 leads (≈$0.14 with an optional model).
5. Main gap: intent worded without known keywords is missed. Next step is an optional model that may only *add* flags, behind the existing reply checker.
