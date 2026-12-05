"""ProjectPulse Streamlit entry point.

Phase 0 placeholder: confirms the environment launches. Contains no business
logic. The real UI is built in Phase 7 on top of the service layer.
"""

import streamlit as st

st.set_page_config(page_title="ProjectPulse", layout="wide")

st.title("ProjectPulse")
st.caption("Project-aware, role-aware intelligence assistant: prototype")
st.warning(
    "SYNTHETIC DEMO: all projects, people and documents are fictional. "
    "Role switching is simulated and is not real authentication."
)
st.info("Phase 0 scaffold is running. Capabilities will be added in later phases.")
