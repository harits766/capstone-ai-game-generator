"""Feedback pengguna -> skor kepuasan -> ikut ranking library (bagian ML).

Skor kepuasan per game (0..1) = rata-rata dari:
  (tepat - 1) / 4, (seru - 1) / 4, persentase "mau main lagi".
Skor ini dicampur ke skor dasar model (tren + daya tarik):
  skor_akhir = (1 - w) * skor_model + w * kepuasan,  w = MAX_WEIGHT * n / (n + HALF_N)
Jadi bobot feedback naik pelan sesuai jumlah feedback (n): 1-2 feedback hampir tidak
menggeser ranking, 20 feedback = bobot 10%, makin banyak mendekati 20%.
Tidak boleh import streamlit.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

MAX_WEIGHT = 0.20
HALF_N = 20
GOOD_FIT = 4  # tepat >= 4 dari 5 dihitung "rekomendasi tepat"


def weight(n: int) -> float:
    n = max(0, int(n))
    return round(MAX_WEIGHT * n / (n + HALF_N), 4)


def per_game(df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Ringkasan feedback per game_id."""
    if df is None or df.empty:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for gid, g in df.groupby("game_id"):
        tepat, seru, lagi = g["tepat"].astype(float), g["seru"].astype(float), g["main_lagi"].astype(float)
        satisfaction = ((tepat.mean() - 1) / 4 + (seru.mean() - 1) / 4 + lagi.mean()) / 3
        out[str(gid)] = {
            "n": int(len(g)),
            "tepat": round(float(tepat.mean()), 2),
            "seru": round(float(seru.mean()), 2),
            "main_lagi": round(float(lagi.mean()), 2),
            "akurasi": round(float((tepat >= GOOD_FIT).mean()), 2),
            "kepuasan": round(float(satisfaction), 4),
            "bobot": weight(len(g)),
            "judul": str(g["game_title"].iloc[-1]),
        }
    return out


def blend(base: float, summary: dict[str, Any] | None) -> float:
    """Campur skor model dengan kepuasan pengguna sesuai bobot."""
    if not summary:
        return base
    w = summary["bobot"]
    return round((1 - w) * base + w * summary["kepuasan"], 4)
