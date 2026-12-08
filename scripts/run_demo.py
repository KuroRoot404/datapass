"""Start the DataPass demo in one command.

    python scripts/run_demo.py            -> seeds local-data/demo.db and opens http://127.0.0.1:8765/
    python scripts/run_demo.py --keep     -> keeps the existing demo data instead of reseeding

The demo uses its own database file, so it never touches real or study data.
"""
import argparse
import os
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="do not reseed the demo database")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    from datapass.config import CONFIG
    os.environ["DATAPASS_DB"] = CONFIG["demo_database_file"]
    os.environ["DATAPASS_DEMO"] = "1"
    from datapass import db                      # noqa: E402
    from datapass.demo import seed_demo          # noqa: E402
    con = db.connect()
    db.load_content(con)
    if not a.keep:
        print("Seeding the demo:", seed_demo(con)["counts"])
    con.close()
    url = f"http://127.0.0.1:{a.port}/"
    print("DataPass demo running at", url, "(Ctrl+C to stop)")
    if not a.no_browser:
        webbrowser.open(url)
    import uvicorn
    uvicorn.run("datapass.api:app", host="127.0.0.1", port=a.port)
