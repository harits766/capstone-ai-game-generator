"""Sambungan bagian ML/GenAI ke app (lihat MISSING.md, "Cara menyambungkan").

App memanggil build_overrides(keys) dari core.adapters.build_services(). Kunci
yang tidak dikembalikan tetap berstatus "belum tersedia" di UI.

- ranker    : ML Engineer (models/), butuh artefak models/artifacts/.
- reader    : GenAI, parser PDF/DOCX/TXT (tanpa API key).
- questions : GenAI, soal dari materi; tanpa LLM pakai soal isian dari kalimat materi.
- designer  : GenAI, desainer game custom; tanpa LLM pakai template mekanik engine.
- agent     : GenAI, Game Master LangChain; tanpa LLM pakai planner cadangan.
- trends    : Data Engineer, data_engineering/data/features/trend_panel.csv.
Kunci `catalog` sengaja tidak diisi: itu slot katalog TAMBAHAN dari PM (opsional);
5 game library sudah dibaca app langsung dari data_engineering/catalog/.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def build_overrides(keys: dict) -> dict:
    """keys berisi isi st.secrets (mis. GEMINI_API_KEY, OPENAI_API_KEY)."""
    overrides: dict = {}

    # --- ML Engineer: ranking library 5 game + metrik model ---
    ranker = None
    try:
        from models.ranker import LibraryRanker

        ranker = LibraryRanker()
        overrides["ranker"] = ranker
    except Exception:
        log.exception("ranker ML tidak bisa dimuat; jalankan `python -m models.train`")

    # --- GenAI Engineer: parser, chain soal, desainer, agent Game Master ---
    try:
        from agent.game_master import GameMaster
        from core.llm.client import LLMRouter
        from core.llm.document import DocumentParser
        from generator.custom_game import CustomGameChain
        from generator.game_content import GameContentChain
        from generator.questions import QuestionChain

        router = LLMRouter(dict(keys or {}))
        questions = QuestionChain(router)
        content = GameContentChain(router)
        designer = CustomGameChain(router)
        overrides["reader"] = DocumentParser()
        overrides["questions"] = questions
        overrides["designer"] = designer
        overrides["agent"] = GameMaster(router, ranker=ranker, questions=questions,
                                        content=content, designer=designer)
    except Exception:
        log.exception("bagian GenAI tidak bisa dimuat")

    # --- Data Engineer: data tren asli ---
    try:
        from engine import trend_data

        if trend_data.available():
            overrides["trends"] = DataTrendSource()
    except Exception:
        log.exception("data tren tidak bisa dimuat")

    return overrides


class DataTrendSource:
    """Adapter `trends`: deret mingguan Wikipedia Pageviews 5 game library."""

    def weekly_series(self) -> dict:
        from engine import trend_data

        return trend_data.weekly_series("wiki_views")

