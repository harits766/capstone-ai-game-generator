"""Gerbang dan halaman Status untuk app admin (admin_app.py).

App user (app.py) cuma berisi halaman host: Chat, Buat Manual, Game Custom.
Halaman data & model (Tren, Model) dan status sistem dipindah ke app admin yang
dikunci password dari secret ADMIN_PASSWORD. Tanpa secret itu admin terkunci.
"""
from __future__ import annotations

import hmac
import time

import streamlit as st

from core import pending
from ui import state

MAX_FAILS = 5
LOCK_SECONDS = 300


def admin_password() -> str:
    try:
        return str(st.secrets.get("ADMIN_PASSWORD", "") or "")
    except Exception:  # tanpa secrets.toml
        return ""


def is_admin() -> bool:
    return bool(st.session_state.get("is_admin"))


def gate() -> None:
    """Hentikan render (st.stop) sampai admin memasukkan password yang benar."""
    if is_admin():
        with st.sidebar:
            if st.button("Keluar admin", key="admin-logout", width="stretch"):
                st.session_state["is_admin"] = False
                st.rerun()
        return
    st.title("🔐 Admin · AI Game Generator")
    st.caption("Status sistem, data tren, dan metrik model.")
    password = admin_password()
    if not password:
        st.error("Admin terkunci: isi secret `ADMIN_PASSWORD` di app ini dulu.")
        st.stop()
    with st.form("admin-login", clear_on_submit=True):
        typed = st.text_input("Password admin", type="password", key="admin-password")
        if st.form_submit_button("Masuk", type="primary", width="stretch"):
            fails = int(st.session_state.get("admin-fails", 0))
            if fails >= MAX_FAILS and time.time() - st.session_state.get("admin-fail-at", 0) < LOCK_SECONDS:
                st.error("Kebanyakan salah. Coba lagi 5 menit lagi.")
            elif hmac.compare_digest(typed.encode(), password.encode()):
                st.session_state.update({"is_admin": True, "admin-fails": 0})
                st.rerun()
            else:
                time.sleep(1)  # perlambat tebak-tebakan password
                st.session_state.update({"admin-fails": fails + 1, "admin-fail-at": time.time()})
                st.error("Password salah.")
    st.stop()


def render(services) -> None:
    """Halaman Status: adapter tiap peran, LLM yang dipakai, dan room aktif."""
    st.title("📊 Status sistem")
    stats = state.get_store().stats()
    st.caption(f"Room aktif di app ini: {stats['active']}/{stats['max_rooms']} · "
               f"total dibuat: {stats['created_total']}")
    rows = []
    for key in pending.ADAPTER_KEYS:
        part = pending.missing(key)
        status = "tersambung" if services.has(key) else "belum tersambung"
        if key == "catalog" and not services.has(key):
            status = "opsional (5 game library dibaca dari data_engineering/catalog)"
        rows.append({"Bagian": part.title, "Pemilik": part.owner, "Status": status})
    st.dataframe(rows, hide_index=True, width="stretch")
    agent = getattr(services, "agent", None)
    router = getattr(agent, "router", None)
    if router is not None:
        st.caption(f"LLM: {router.status()}")
    st.caption("Room disimpan di memori app host, jadi app admin yang di-deploy terpisah "
               "tidak melihat room yang sedang berjalan di sana.")
