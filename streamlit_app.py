"""Run the DataPass demo on Streamlit (Community Cloud or `streamlit run`).
 
    streamlit run streamlit_app.py
 
Streamlit owns the root page (datapass_page.py). The unchanged DataPass
FastAPI app answers /api/... and serves the web app at /app/.
The demo database is reseeded at each start, with synthetic data only.
"""
import os
import sys
from pathlib import Path
 
from starlette.routing import Mount
import streamlit as st
 
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
 
from datapass.config import CONFIG  # noqa: E402
 
os.environ["DATAPASS_DB"] = CONFIG["demo_database_file"]
os.environ["DATAPASS_DEMO"] = "1"
Path(CONFIG["demo_database_file"]).parent.mkdir(parents=True, exist_ok=True)
 
from datapass import db  # noqa: E402
from datapass.demo import seed_demo  # noqa: E402
 
_con = db.connect()
db.load_content(_con)
seed_demo(_con)
_con.close()
 
from datapass.api import app as datapass_app  # noqa: E402
 
 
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
 
 
app = st.App(
    ROOT / "datapass_page.py",
    routes=[Mount("/api", app=_keep_full_path(datapass_app)),
            Mount("/app", app=_keep_full_path(datapass_app))],
)
 