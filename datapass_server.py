"""Prepare DataPass for Streamlit: seed the demo database once, build the API app.

Python runs a module only once per process, even if several visitors open the
app at the same time (the import lock serialises them). Streamlit may re-run
streamlit_app.py, but this module stays in memory, so the demo is seeded once.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from datapass.config import CONFIG  # noqa: E402

os.environ["DATAPASS_DB"] = CONFIG["demo_database_file"]
os.environ["DATAPASS_DEMO"] = "1"
Path(CONFIG["demo_database_file"]).parent.mkdir(parents=True, exist_ok=True)

from datapass import db  # noqa: E402
from datapass.demo import seed_demo  # noqa: E402

# Streamlit may reload this module when the code changes on GitHub
# ("Updated app!"). The environment flag lives as long as the process,
# so a reload never reseeds a database that is already in use.
if os.environ.get("DATAPASS_SEEDED") != "1":
    _con = db.connect()
    try:
        db.load_content(_con)
        seed_demo(_con)
    finally:
        _con.close()
    os.environ["DATAPASS_SEEDED"] = "1"

from datapass.api import app as _datapass_app  # noqa: E402


def _keep_full_path(inner):
    """Give DataPass the full URL path (/api/..., /app/...), as when it runs alone."""
    async def asgi(scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = dict(scope)
            prefix = scope.get("root_path", "")
            path = scope["path"]
            if prefix and not path.startswith(prefix):
                path = prefix + path
            scope["path"], scope["root_path"] = path, ""
            scope.pop("raw_path", None)
        await inner(scope, receive, send)
    return asgi


datapass_asgi = _keep_full_path(_datapass_app)
