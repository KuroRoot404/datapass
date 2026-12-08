"""Recreate the demo learners in local-data/demo.db (or the file in DATAPASS_DB).

    python scripts/seed_demo.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __name__ == "__main__":
    from datapass.config import CONFIG
    os.environ.setdefault("DATAPASS_DB", CONFIG["demo_database_file"])
    from datapass import db                      # noqa: E402
    from datapass.demo import seed_demo          # noqa: E402
    con = db.connect()
    db.load_content(con)
    print(seed_demo(con))
