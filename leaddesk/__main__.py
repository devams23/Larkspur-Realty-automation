"""python -m leaddesk [--config config.yaml] [--input pack] [--output results] [--log-level INFO]"""
import argparse
import logging
import sys
import time
from collections import Counter
from pathlib import Path

from .config import DEFAULT_PATH, load_config
from .pipeline import run, write_json

log = logging.getLogger("leaddesk")


def setup_logging(level, log_file):
    """Send the run's log to the screen and to a file, so a run is never a black box.

    Takes: a level name ("DEBUG" shows every per-lead detail, "INFO" the main steps)
           and the path of the log file to write.
    Returns: nothing. Old handlers are removed first, so running twice never doubles the lines.
    """
    log.handlers.clear()
    log.setLevel(level.upper())
    log.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)-19s %(message)s", "%H:%M:%S")
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    for handler in (logging.StreamHandler(sys.stderr), logging.FileHandler(log_file, "w", "utf-8")):
        handler.setFormatter(fmt)
        log.addHandler(handler)


def count_outcomes(leads):
    """Count what happened to the leads, for the summary line and run_log.json.

    Takes: the finished leads.
    Returns: a Counter such as {"leads": 30, "replies drafted": 13, "needs review": 14, ...}.
    """
    count = Counter()
    for l in leads:
        count["leads"] += 1
        count["replies drafted"] += bool(l["reply_draft"])
        count["needs review"] += l["needs_review"]
        count["escalated"] += l["escalate_to_human"]
        count["opted out"] += l["opt_out"]
        count["duplicates"] += bool(l["duplicate_of"])
    return count


def main(argv=None):
    """Run the whole lead desk once: read the pack, decide every lead, write the results.

    Takes: command-line arguments (None means the real command line).
    Returns: nothing. Writes leads.json, run_log.json and run.log into the output folder.
    """
    p = argparse.ArgumentParser(description="Lead desk: read the pack, write results/leads.json")
    p.add_argument("--config", default=str(DEFAULT_PATH))
    p.add_argument("--input")
    p.add_argument("--output")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = p.parse_args(argv)

    config = load_config(args.config)
    base = Path(args.config).resolve().parent
    input_dir = Path(args.input) if args.input else base / config["input_dir"]
    output_dir = Path(args.output) if args.output else base / config["output_dir"]
    setup_logging(args.log_level, output_dir / "run.log")

    started = time.perf_counter()
    log.info("run started: input=%s output=%s config=%s", input_dir, output_dir, args.config)
    leads, problems, load = run(config, input_dir)
    count = count_outcomes(leads)

    write_json(output_dir / "leads.json", leads)
    # No timestamps in run_log.json, so two runs on the same input give byte-identical files.
    write_json(output_dir / "run_log.json", {
        "input_dir": input_dir.name,
        "counts": dict(count),
        "new_leads_per_agent": load,
        "problems": problems,
        "model_calls": 0,
        "cost_usd": 0.0,
    })
    log.info("wrote %s and run_log.json", output_dir / "leads.json")
    for problem in problems:
        log.warning("problem: %s", problem)
    log.info("new leads per agent: %s", ", ".join(f"{a}={n}" for a, n in load.items()))
    log.info("run finished in %.2fs: %s", time.perf_counter() - started,
             ", ".join(f"{v} {k}" for k, v in count.items()))


if __name__ == "__main__":
    main()
