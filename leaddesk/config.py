"""Load config.yaml once and give the rest of the code plain Python values."""
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


def load_config(path=DEFAULT_PATH):
    """Read config.yaml.

    Takes: the path to the config file.
    Returns: the config as plain Python dicts and lists.
    """
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
