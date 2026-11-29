"""Load config.yaml once and give the rest of the code plain Python values."""
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


def load_config(path=DEFAULT_PATH):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
