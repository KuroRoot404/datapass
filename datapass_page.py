"""DataPass on Streamlit: the page shown at the root of the Streamlit app.

The real DataPass web app is served by streamlit_app.py at app/;
this page only embeds it, so the demo looks the same as on a laptop.

The address of app/ is built from the page's real URL. On Streamlit Cloud
the app lives under a prefix (/~/+/), so a bare "/app/" would point back
to this very page and nest it in itself forever.
"""
import streamlit as st

st.set_page_config(page_title="DataPass demo", layout="wide")

base = st.context.url or ""
if not base.endswith("/"):
    base += "/"

# Safety net: if app/ ever answers with this page instead of DataPass,
# stop here rather than embedding the page inside itself again and again.
if base.rstrip("/").endswith("/app"):
    st.error("DataPass is not reachable at app/ on this server.")
    st.stop()

app_url = base + "app/" if base.startswith("http") else "/app/"

st.markdown("**DataPass demo** (synthetic demo data). "
            f"[Open the app in a full tab]({app_url})")
st.iframe(app_url, height=900)
