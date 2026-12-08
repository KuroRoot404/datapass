"""Loads config.json once. Import CONFIG anywhere you need a parameter."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def path(key: str) -> Path:
    """Return a file path from the config, relative to the repository root."""
    return ROOT / CONFIG[key]
