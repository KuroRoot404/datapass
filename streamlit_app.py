"""DataPass on Streamlit: the page shown at the root of the Streamlit app.

The real DataPass web app is served by streamlit_server.py at /app/;
this page only embeds it, so the demo looks the same as on a laptop.
"""
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="DataPass demo", layout="wide")
st.markdown("**DataPass demo** (synthetic demo data). "
            "[Open the app in a full tab](/app/)")
components.iframe("/app/", height=900, scrolling=True)
