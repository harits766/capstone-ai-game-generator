"""AI Game Generator: app ADMIN, terpisah dari app host/peserta (app.py).

Deploy sebagai app Streamlit kedua dari repo yang sama (main file: admin_app.py),
lalu isi secret ADMIN_PASSWORD. Isinya: Status sistem, Tren, Model.
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Admin · AI Game Generator", page_icon="🔐", layout="wide")

from ui import admin, model, state, trends  # noqa: E402

PAGES = {"Status": admin, "Tren": trends, "Model": model}


def main() -> None:
    admin.gate()
    services = state.get_services()
    with st.sidebar:
        st.markdown("## 🔐 Admin")
    choice = st.sidebar.radio("Halaman", list(PAGES), key="nav")
    PAGES[choice].render(services)


main()
