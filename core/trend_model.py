"""Model tren: prediksi minat minggu depan (5 model + 2 baseline).

Pemilik: ML Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

import pandas as pd


def build_features(panel: pd.DataFrame) -> pd.DataFrame:
    raise NotImplementedError("TODO(ML Engineer): lag, rolling mean, growth, dll")


def predict_next_week(panel: pd.DataFrame) -> pd.Series:
    """Skor tren per game_id untuk minggu depan."""
    raise NotImplementedError("TODO(ML Engineer)")
