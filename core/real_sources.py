"""Penarik data tren nyata: Wikipedia Pageviews + Google Trends Indonesia.

Pemilik: Data Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

import pandas as pd


def fetch_wikipedia_pageviews(article: str, weeks: int = 52) -> pd.DataFrame:
    """Pageviews mingguan satu artikel. Kolom: week, views."""
    raise NotImplementedError("TODO(Data Engineer)")


def fetch_google_trends(keyword: str, geo: str = "ID") -> pd.DataFrame:
    """Skor Google Trends mingguan. Kolom: week, score."""
    raise NotImplementedError("TODO(Data Engineer)")
