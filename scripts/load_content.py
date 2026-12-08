"""Fill the SQLite database from the JSON content bank. Safe to run several times.

    python scripts/load_content.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datapass import db                      # noqa: E402
from datapass.audit import audit             # noqa: E402
from datapass.content import get_content     # noqa: E402

if __name__ == "__main__":
    problems = audit(get_content().bank)
    if problems:
        print("Content audit failed; fix these first (python -m datapass.audit):")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    counts = db.load_content(db.connect())
    print("Loaded:", ", ".join(f"{v} {k}" for k, v in counts.items()))
