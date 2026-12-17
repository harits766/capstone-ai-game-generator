"""Bagian ML Engineer: model tren, model daya tarik, dan ranking library 5 game.

Isi folder:
- common.py  : path data Data Engineer dan artefak model.
- trend.py   : model tren minat mingguan (5 model + 2 baseline).
- appeal.py  : model daya tarik / cold start dari data BoardGameGeek.
- scoring.py : skor library (tren + daya tarik) dan kecocokan dengan acara.
- ranker.py  : LibraryRanker, implementasi core.adapters.GameRanker.
- train.py   : latih ulang semua model: `python -m models.train`.

App membaca artefak di models/artifacts/ lewat LibraryRanker. Tidak ada
pelatihan saat app jalan. Modul ini tidak boleh import streamlit.
"""
from __future__ import annotations

__all__ = ["LibraryRanker"]


def __getattr__(name: str):
    if name == "LibraryRanker":
        from models.ranker import LibraryRanker

        return LibraryRanker
    raise AttributeError(name)
