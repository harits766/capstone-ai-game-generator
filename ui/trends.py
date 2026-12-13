"""Halaman Tren: menampilkan data tren bila sudah ada, atau status jujur bila belum.

Halaman ini tidak membuat angka sendiri. Grafik butuh data/real/ dari Harits,
ranking Top-10 butuh models/ dari Raja, nama game butuh katalog dari Okta.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.pending import PartUnavailable
from ui import components as C
from ui import state


def _series(services):
    if not services.has("trends"):
        return None, services.missing_part("trends")
    try:
        return services.trends.weekly_series(), None
    except PartUnavailable as exc:
        return None, exc.missing


def _chart(series: dict[str, list[tuple[str, float]]]) -> None:
    if not series:
        st.info("Sumber data tren sudah tersambung, tetapi belum mengirim deret mingguan.")
        return
    index = [week for week, _ in next(iter(series.values()))]
    frame = pd.DataFrame({title: [v for _, v in points] for title, points in series.items()},
                         index=index)
    st.line_chart(frame, height=280)
    st.caption("Indeks minat mingguan dari sumber data yang tersambung.")


def render(services) -> None:
    st.title("📈 Tren Game")
    st.caption("Minat tiap game per minggu dan ranking library Top-10.")

    st.markdown("#### Grafik minat mingguan")
    series, missing_trends = _series(services)
    if missing_trends is not None:
        C.missing_part_card(missing_trends, what="Data tren mingguan")
    else:
        _chart(series)

    st.markdown("#### Library Top-10")
    games, missing_rank = state.ranked_games(10)
    if missing_rank is not None:
        C.missing_part_card(missing_rank, what="Ranking library Top-10")
    elif not games:
        st.info("Ranking sudah tersambung, tetapi belum mengembalikan game.")
    else:
        rows = [
            {"Game": g.title, "Mekanik": g.mechanic, "Skor": round(g.score, 3),
             "Tren": round(g.trend_delta, 3), "Custom": "ya" if g.is_custom else ""}
            for g in games
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    catalog, missing_catalog = state.catalog_games()
    if missing_catalog is not None:
        st.markdown("#### Katalog game")
        C.missing_part_card(missing_catalog, what="Katalog 15 game")
    elif catalog:
        with st.expander(f"Katalog game ({len(catalog)})"):
            for card in catalog:
                C.game_card(card)

    slot = state.get_custom_slot().card
    if slot is not None:
        st.markdown("#### Slot game custom")
        C.game_card(slot)
