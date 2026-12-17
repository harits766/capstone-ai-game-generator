"""Halaman admin Ground Truth (port dari page_ground_truth versi solo).

Satu acuan isi & urutan library: Top-3 aktual per minggu masih sama? Backtest
ranking model di periode test. Integritas data & artefak. Angka dari file
models/ground_truth.py, tidak dikarang.
"""
from __future__ import annotations

import streamlit as st

from models import ground_truth
from ui import theme


def render(services) -> None:
    theme.hero("✅ Ground Truth", "Satu acuan isi & urutan library. Tiap minggu dicek: Top-3 masih sama? "
                                  "Backtest ranking di periode test. Integritas data & aturan.")
    snap = ground_truth.snapshot()
    if snap["weeks"].empty:
        st.warning("Data tren (data_engineering/data/features/trend_panel.csv) belum ada.")
        return
    (st.success if snap["integrity_ok"] else st.error)(
        f"Verdict minggu {snap['week']}: **{snap['verdict']}** · overlap Top-3 {snap['overlap']}/3 · "
        f"backtest P@3 {snap['precision_at_3']}")
    c = st.columns(3)
    c[0].metric("Verdict", snap["verdict"])
    c[1].metric("Overlap dg minggu lalu", f"{snap['overlap']}/3")
    c[2].metric("Backtest P@3", snap["precision_at_3"] if snap["precision_at_3"] is not None else "-")
    st.caption(f"Top-3 minggu ini: {snap['top3']}")
    st.markdown("#### Riwayat Top-3 per minggu")
    st.line_chart(snap["weeks"].set_index("minggu")["overlap"].astype(float), height=220)
    st.dataframe(snap["weeks"], hide_index=True, width="stretch")
    md = ground_truth.to_markdown(snap)
    st.download_button("⬇️ Unduh GROUND_TRUTH.md", md.encode("utf-8"), "GROUND_TRUTH.md")
    with st.expander("Isi GROUND_TRUTH.md"):
        st.markdown(md)
