"""AI Game Generator — entry point Streamlit.

Router sederhana lewat st.query_params:
  ?room=CODE&host=TOKEN  -> tampilan host
  ?room=CODE             -> tampilan peserta
  tanpa room             -> halaman chat / buat manual / game custom

Halaman data & model (Tren, Model) ada di app admin terpisah: admin_app.py.
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AI Game Generator", page_icon="🎲", layout="centered",
                   initial_sidebar_state="auto")

from core.contracts import ValidationError  # noqa: E402
from ui import chat, custom_game, host, manual, player, state  # noqa: E402

PAGES = {
    "Chat dengan Game Master": chat,
    "Buat Manual": manual,
    "Game Custom": custom_game,
}


def _sidebar(services) -> None:
    """Sidebar host: cara pakai singkat. Status sistem ada di app admin."""
    with st.sidebar:
        st.markdown("## 🎲 AI Game Generator")
        st.caption("1. Ceritakan acaramu ke Game Master (unggah materi kalau ada).\n\n"
                   "2. Game Master memilih game dan menyiapkan soal.\n\n"
                   "3. Buka room, peserta scan QR pakai HP.")


def main() -> None:
    store = state.get_store()
    store.tick_all()  # majukan fase yang deadline-nya lewat
    services = state.get_services()
    _sidebar(services)

    code = (state.param("room") or "").strip().upper()
    if code:
        try:
            room = store.get(code)
        except ValidationError:
            room = None
        if room is None:
            st.error(f"Room `{code}` tidak ditemukan atau sudah dihapus.")
            if st.button("Kembali ke beranda"):
                state.clear_room_params()
                st.rerun()
            return
        token = state.param("host") or st.session_state.get(f"host-token-{code}")
        if token and room.is_host(token):
            st.session_state[f"host-token-{code}"] = token
            host.render(store, code, token)
        else:
            pid = st.session_state.get(f"pid-{code}") or state.param("pid")
            player.render(store, code, pid)
        return

    st.title("🎲 AI Game Generator")
    st.caption("Game party dari materi acara. Host buka room, peserta main dari HP.")
    choice = st.sidebar.radio("Halaman", list(PAGES), key="nav")
    PAGES[choice].render(services)


main()
