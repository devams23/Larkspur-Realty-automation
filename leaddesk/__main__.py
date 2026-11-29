"""python -m leaddesk [--config config.yaml] [--input pack] [--output results]"""
import argparse
from collections import Counter
from pathlib import Path

from .config import DEFAULT_PATH, load_config
from .pipeline import run, write_json


def main(argv=None):
    p = argparse.ArgumentParser(description="Lead desk: read the pack, write results/leads.json")
    p.add_argument("--config", default=str(DEFAULT_PATH))
    p.add_argument("--input")
    p.add_argument("--output")
    args = p.parse_args(argv)

    config = load_config(args.config)
    base = Path(args.config).resolve().parent
    input_dir = Path(args.input) if args.input else base / config["input_dir"]
    output_dir = Path(args.output) if args.output else base / config["output_dir"]

    leads, problems, load = run(config, input_dir)
    count = Counter()
    for l in leads:
        count["leads"] += 1
        count["replies drafted"] += bool(l["reply_draft"])
        count["needs review"] += l["needs_review"]
        count["escalated"] += l["escalate_to_human"]
        count["opted out"] += l["opt_out"]
        count["duplicates"] += bool(l["duplicate_of"])

    write_json(output_dir / "leads.json", leads)
    # No timestamps in the log, so two runs on the same input give byte-identical files.
    write_json(output_dir / "run_log.json", {
        "input_dir": input_dir.name,
        "counts": dict(count),
        "new_leads_per_agent": load,
        "problems": problems,
        "model_calls": 0,
        "cost_usd": 0.0,
    })
    print(", ".join(f"{v} {k}" for k, v in count.items()))
    for problem in problems:
        print("problem:", problem)
    print(f"wrote {output_dir / 'leads.json'}")


if __name__ == "__main__":
    main()
