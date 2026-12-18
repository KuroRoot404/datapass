"""Run the DataPass demo on Streamlit (Community Cloud or `streamlit run`).

    streamlit run streamlit_app.py

- datapass_server.py seeds the demo database (once) and wraps the FastAPI app.
- datapass_page.py is the Streamlit page shown at the root.
The unchanged DataPass app answers /api/... and serves the web app at /app/.
Synthetic demo data only.
"""
from pathlib import Path

import streamlit as st
from starlette.routing import Mount

from datapass_server import ROOT, datapass_asgi

app = st.App(
    Path(ROOT) / "datapass_page.py",
    routes=[Mount("/api", app=datapass_asgi),
            Mount("/app", app=datapass_asgi)],
)
