"""Halaman Model: metrik model tren dan model daya tarik.

Angka hanya tampil kalau bagian ML sudah mengirimnya. Tanpa itu halaman ini
menjelaskan apa yang ditunggu dan dari siapa.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.pending import PartUnavailable
from ui import components as C


def _report(services):
    if not services.has("ranker"):
        return None, services.missing_part("ranker")
    try:
        return services.ranker.model_report() or {}, None
    except PartUnavailable as exc:
        return None, exc.missing


def _table(title: str, payload) -> None:
    if not payload:
        return
    st.markdown(f"#### {title}")
    rows = payload if isinstance(payload, list) else [payload]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def render(services) -> None:
    st.title("🤖 Model")
    st.caption("Hasil evaluasi model tren dan model daya tarik (cold start).")

    report, missing = _report(services)
    if missing is not None:
        C.missing_part_card(missing, what="Metrik model")
        st.markdown(
            "Halaman ini akan menampilkan tabel perbandingan model dan baseline, "
            "Precision@10, serta ROC-AUC begitu `model_report()` mengirim angkanya. "
            "Sampai saat itu halaman sengaja dibiarkan kosong, bukan diisi contoh."
        )
        with st.expander("Bentuk data yang app harapkan"):
            st.code(
                '{\n'
                '  "trend_model": {\n'
                '    "models": [{"model": "...", "MAE": 0.0, "akurasi_arah": 0.0}],\n'
                '    "precision_at_10": 0.0\n'
                '  },\n'
                '  "appeal_model": {"ROC-AUC": 0.0, "data": "BoardGameGeek"},\n'
                '  "updated": "YYYY-MM-DD"\n'
                '}',
                language="json",
            )
        return

    trend = report.get("trend_model", {})
    _table("Model tren vs baseline", trend.get("models"))
    if trend.get("precision_at_10") is not None:
        st.metric("Precision@10", trend["precision_at_10"])
    _table("Model daya tarik (cold start)", report.get("appeal_model"))
    if not trend and not report.get("appeal_model"):
        st.info("Bagian ML sudah tersambung, tetapi laporan model masih kosong.")
    if report.get("updated"):
        st.caption(f"Diperbarui {report['updated']}")

    with st.expander("Cara menyambung model"):
        st.markdown(
            "App memanggil `GameRanker` dari `core/adapters.py`: `top_games()` dan "
            "`model_report()`. Daftarkan implementasi di `integrations.py` lewat "
            "`build_overrides()` dengan kunci `ranker`; halaman ini langsung memakainya."
        )
