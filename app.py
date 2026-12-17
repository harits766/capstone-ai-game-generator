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
from ui import chat, custom_game, host, manual, player, state, theme  # noqa: E402

# Sama dengan app solo: Buat Game (chat + materi) dan Game Custom; Buat Manual = tambahan App Dev.
PAGES = {
    "Buat Game": chat,
    "Game Custom": custom_game,
    "Buat Manual": manual,
}


def _sidebar(services) -> None:
    """Sidebar host: cara pakai singkat. Status sistem ada di app admin."""
    with st.sidebar:
        st.markdown("## 🎲 AI Game Generator")
        st.caption("1. Ceritakan acaramu ke Game Master (unggah materi kalau ada).\n\n"
                   "2. Game Master memilih game dan menyiapkan soal.\n\n"
                   "3. Buka room, peserta scan QR pakai HP.")
        rooms = [(c, t) for c, t in state.hosted_rooms() if _room_alive(c)]
        if rooms:
            st.markdown("#### Room aktif")
            for code, token in rooms:
                if st.button(f"🎛️ Balik ke room {code}", key=f"back-room-{code}", width="stretch"):
                    state.set_param("room", code)
                    state.set_param("host", token)
                    st.rerun()


def _room_alive(code: str) -> bool:
    try:
        return state.get_store().get(code) is not None
    except ValidationError:
        return False


def main() -> None:
    theme.inject_css()
    store = state.get_store()
    store.tick_all()  # majukan fase yang deadline-nya lewat
    services = state.get_services()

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
            _sidebar(services)
            host.render(store, code, token)
        else:
            pid = st.session_state.get(f"pid-{code}") or state.param("pid")
            player.render(store, code, pid)
        return

    _sidebar(services)
    choice = st.sidebar.radio("Halaman", list(PAGES), key="nav")
    PAGES[choice].render(services)


main()
