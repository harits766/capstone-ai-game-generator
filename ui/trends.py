"""Halaman Tren: data tren asli dari Data Engineer + library 5 game + 1 slot custom.

Grafik membaca data_engineering/data/features/trend_panel.csv (Wikipedia
Pageviews + Google Trends Indonesia). Tidak ada angka buatan. Skor/ranking
hanya tampil bila model ML sudah tersambung; tanpa itu tabel hanya memuat data
tren mentah, bukan ranking.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core import config
from core.pending import PartUnavailable
from engine import trend_data
from ui import components as C
from ui import state


def _series(services, metric: str):
    """File Data Engineer lebih dulu (mendukung pilihan metrik); kalau tidak ada, adapter `trends`."""
    if trend_data.available():
        return trend_data.weekly_series(metric), None
    if services.has("trends"):
        try:
            return services.trends.weekly_series(), None
        except PartUnavailable as exc:
            return None, exc.missing
    if trend_data.available():
        return trend_data.weekly_series(metric), None
    return None, services.missing_part("trends")


def _chart(series: dict[str, list[tuple[str, float]]], caption: str) -> None:
    if not series:
        st.info("Sumber data tren sudah tersambung, tetapi belum mengirim deret mingguan.")
        return
    frame = pd.DataFrame({
        title: pd.Series({week: v for week, v in points}) for title, points in series.items()
    }).sort_index()
    st.line_chart(frame, height=280)
    st.caption(caption)


def _summary_table() -> None:
    rows = trend_data.latest_summary()
    if not rows:
        return
    table = [
        {
            "Game": r.title,
            "Minggu": r.week,
            "Wikipedia (kunjungan)": int(r.wiki_views),
            "Δ vs minggu lalu": "-" if r.wiki_change_pct is None else f"{r.wiki_change_pct:+.0f}%",
            "Google Trends ID": round(r.gtrends, 1),
        }
        for r in rows
    ]
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    st.caption("Data tren mentah, bukan ranking. Skor dan ranking dihitung model ML.")


def render(services) -> None:
    st.title("📈 Tren Game")
    st.caption(f"Minat tiap game per minggu untuk library {config.LIBRARY_SIZE} game "
               f"+ {config.CUSTOM_SLOTS} slot custom.")

    st.markdown("#### Grafik minat mingguan")
    metric = st.radio("Sumber data", list(trend_data.METRICS), key="trend-metric",
                      format_func=trend_data.METRICS.get, horizontal=False)
    series, missing_trends = _series(services, metric)
    if missing_trends is not None:
        C.missing_part_card(missing_trends, what="Data tren mingguan")
    else:
        _chart(series, trend_data.METRICS[metric])

    st.markdown(f"#### Library {config.LIBRARY_SIZE} game + {config.CUSTOM_SLOTS} custom")
    _summary_table()

    games, missing_rank = state.ranked_games(config.LIBRARY_SIZE)
    if missing_rank is not None:
        C.missing_part_note(missing_rank)
    elif games:
        rows = [
            {"Game": g.title, "Mekanik": g.mechanic, "Skor": round(g.score, 3),
             "Tren": round(g.trend_delta, 3), "Custom": "ya" if g.is_custom else ""}
            for g in games
        ]
        st.markdown("**Skor dari model ML**")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    library = state.library_games()
    if library:
        with st.expander(f"Katalog library ({len(library)} game)"):
            for g in library:
                st.markdown(f"**{g.name}** · {g.players_min}-{g.players_max} pemain · "
                            f"±{g.duration_min} menit\n\n{g.description}")

    slot = state.get_custom_slot().card
    st.markdown("#### Slot game custom")
    if slot is None:
        st.caption("Slot custom masih kosong. Isi lewat halaman Game Custom.")
    else:
        C.game_card(slot)
