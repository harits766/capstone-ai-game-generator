"""Sambungan bagian ML/GenAI ke app (lihat MISSING.md, "Cara menyambungkan").

App memanggil build_overrides(keys) dari core.adapters.build_services(). Kunci
yang tidak dikembalikan tetap berstatus "belum tersedia" di UI.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def build_overrides(keys: dict) -> dict:
    """keys berisi isi st.secrets (mis. GEMINI_API_KEY, OPENAI_API_KEY)."""
    overrides: dict = {}

    # --- ML Engineer: ranking library 5 game + metrik model ---
    try:
        from models.ranker import LibraryRanker

        overrides["ranker"] = LibraryRanker()
    except Exception:
        log.exception("ranker ML tidak bisa dimuat; jalankan `python -m models.train`")

    return overrides
