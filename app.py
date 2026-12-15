"""AI Game Generator — entry point Streamlit.

Router sederhana lewat st.query_params:
  ?room=CODE&host=TOKEN  -> tampilan host
  ?room=CODE             -> tampilan peserta
  tanpa room             -> halaman chat / buat manual / game custom / tren / model
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AI Game Generator", page_icon="🎲", layout="centered",
                   initial_sidebar_state="auto")

from core.contracts import ValidationError  # noqa: E402
from ui import chat, custom_game, host, manual, model, player, state, trends  # noqa: E402

PAGES = {
    "Chat dengan Game Master": chat,
    "Buat Manual": manual,
    "Game Custom": custom_game,
    "Tren": trends,
    "Model": model,
}


def _sidebar(services) -> None:
    with st.sidebar:
        st.markdown("## 🎲 AI Game Generator")
        stats = state.get_store().stats()
        st.caption("Engine room, QR, dan timer: siap (bagian App Developer).")
        st.caption(f"Room aktif: {stats['active']}/{stats['max_rooms']} · "
                   f"total dibuat: {stats['created_total']}")
        parts = services.missing_list()
        if parts:
            st.caption(f"Bagian tim lain belum tersambung: {len(parts)}.")
            with st.expander("Apa yang belum ada"):
                for part in parts:
                    st.markdown(
                        f"- **{part.title}** — {part.paths_text} · {part.owner}"
                    )
                st.caption("Daftar lengkap beserta format data: MISSING.md.")
        else:
            st.caption("Semua adapter tim lain sudah tersambung.")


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
