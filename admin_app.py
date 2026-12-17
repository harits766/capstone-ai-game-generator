"""AI Game Generator: app ADMIN, terpisah dari app host/peserta (app.py).

Deploy sebagai app Streamlit kedua dari repo yang sama (main file: admin_app.py),
lalu isi secret ADMIN_PASSWORD. Isinya (sama dengan admin app solo): Status sistem,
Tren, Ground Truth, Model, plus Feedback & Alert (feedback pengguna, drift, saran retrain).
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Admin · AI Game Generator", page_icon="🔐", layout="wide")

from ui import admin, feedback, ground_truth, model, state, theme, trends  # noqa: E402

PAGES = {"Feedback & Alert": feedback, "Status": admin, "Tren": trends, "Ground Truth": ground_truth,
         "Model": model}


def main() -> None:
    theme.inject_css()
    admin.gate()
    services = state.get_services()
    with st.sidebar:
        st.markdown("## 🔐 Admin")
    choice = st.sidebar.radio("Halaman", list(PAGES), key="nav")
    PAGES[choice].render(services)


main()
