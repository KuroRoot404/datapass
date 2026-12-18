"""DataPass on Streamlit: the page shown at the root of the Streamlit app.

The real DataPass web app is served by streamlit_app.py at /app/;
this page only embeds it, so the demo looks the same as on a laptop.

On Streamlit Community Cloud (*.streamlit.app) the app itself is served
under the /~/+/ prefix, behind Cloud's own page. A bare /app/ would hit
Cloud's page, not DataPass, and keep loading forever.
"""
from urllib.parse import urlparse

import streamlit as st

st.set_page_config(page_title="DataPass demo", layout="wide")

url = st.context.url or ""
host = urlparse(url).hostname or ""

# Safety net: never embed this page inside itself.
if urlparse(url).path.rstrip("/").endswith("/app"):
    st.error("DataPass is not reachable at app/ on this server.")
    st.stop()

app_url = "/~/+/app/" if host.endswith(".streamlit.app") else "/app/"

st.markdown("**DataPass demo** (synthetic demo data).")
st.iframe(app_url, height=900)
