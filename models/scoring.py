"""Skor library 5 game: tren + daya tarik (saat latih) dan kecocokan acara (saat app jalan).

skor_dasar  = 0,65 x skor_tren + 0,35 x skor_daya_tarik            (dihitung di train.py)
  skor_tren = 0,40 momentum Wikipedia  (prediksi minggu depan - rata-rata 4 minggu, model tren)
            + 0,30 momentum Google Trends ID (prediksi minggu depan vs rata-rata 4 minggu)
            + 0,30 level minat Wikipedia minggu ini
            (tiap komponen dinormalisasi 0-1 di antara 5 game library)
  skor_daya_tarik = peluang "disukai" dari model daya tarik BGG (0-1)

skor_akhir  = 0,6 x skor_dasar + 0,4 x kecocokan_acara              (dihitung di ranker)
  kecocokan = rata-rata kecocokan jumlah pemain, durasi, dan jenis acara.
  Jumlah pemain di luar batas katalog -> skor akhir dikali 0,5.

Bobot adalah keputusan desain ML (bukan hasil latih) dan dicatat di model_report.
Tidak boleh import streamlit.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

W_TREND, W_APPEAL = 0.65, 0.35
W_BASE, W_FIT = 0.6, 0.4
OUT_OF_RANGE_PENALTY = 0.5

# Mekanik engine terdekat untuk game yang belum punya mekanik sendiri di engine
# (engine.library.PLAYABLE_MECHANIC milik App Developer hanya memetakan kuis_kilat).
# Dipakai untuk tampilan dan untuk room pengganti; game tetap ditandai belum bisa
# dimainkan dengan aturan aslinya.
NEAREST_MECHANIC = {
    "kuis_kilat": "speed",
    "tabu_kilat": "kubu",
    "satu_frekuensi": "kubu",
    "undercover": "sabotage",
    "gelombang_pikiran": "kubu",
}

# Preferensi jenis acara (tag yang dipakai App/PM: kajian, kelas, sosialisasi, arisan).
_MATERIAL_EVENTS = {"kajian", "kelas", "sosialisasi"}


def minmax(s: pd.Series) -> pd.Series:
    s = s.astype(float).fillna(0.0)
    rng = s.max() - s.min()
    return (s - s.min()) / rng if rng > 0 else pd.Series(0.5, index=s.index)


def library_base_scores(latest: pd.DataFrame, appeal: dict[str, float]) -> pd.DataFrame:
    """latest = baris minggu terakhir game library + kolom pred_<sinyal>_next."""
    cur = latest[latest["role"] == "library"].copy()
    cur["wiki_momentum"] = cur["pred_wiki_log_next"] - cur["wiki_log_roll4"]
    cur["gtrends_momentum"] = ((cur["pred_gtrends_next"] - cur["gtrends_roll4"])
                               / (cur["gtrends_roll4"].abs() + 1.0))
    cur["appeal_score"] = cur["game_id"].map(appeal).fillna(0.0)
    cur["trend_score"] = (0.40 * minmax(cur["wiki_momentum"])
                          + 0.30 * minmax(cur["gtrends_momentum"])
                          + 0.30 * minmax(cur["wiki_log"]))
    cur["base_score"] = W_TREND * cur["trend_score"] + W_APPEAL * cur["appeal_score"]
    # perkiraan perubahan kunjungan Wikipedia minggu depan (0,05 = naik 5%)
    cur["trend_delta"] = np.exp(cur["pred_wiki_log_next"] - cur["wiki_log"]) - 1.0
    cur = cur.sort_values("base_score", ascending=False)
    cur["rank"] = range(1, len(cur) + 1)
    cur["week_start"] = pd.to_datetime(cur["week_start"]).dt.strftime("%Y-%m-%d")
    cols = ["rank", "game_id", "week_start", "wiki_views", "wiki_log", "pred_wiki_log_next",
            "wiki_momentum", "gtrends", "pred_gtrends_next", "gtrends_momentum",
            "trend_score", "appeal_score", "base_score", "trend_delta"]
    return cur[cols].round(4).reset_index(drop=True)


def players_fit(game: dict, players: int) -> float:
    lo, hi = int(game.get("players_min", 2)), int(game.get("players_max", 30))
    ilo = int(game.get("players_ideal_min", lo))
    ihi = int(game.get("players_ideal_max", hi))
    if ilo <= players <= ihi:
        return 1.0
    if lo <= players <= hi:
        return 0.6
    return 0.0


def duration_fit(game: dict, minutes: int) -> float:
    need = max(1, int(game.get("duration_min", 10)) + int(game.get("setup_min", 0)))
    return 1.0 if minutes >= need else max(0.0, minutes / need)


def event_fit(game: dict, event_type: str, topic: str = "") -> float:
    """Kajian/kelas/sosialisasi butuh game yang soalnya bisa diambil dari materi.

    Arisan/santai lebih cocok dengan game sosial (tim atau deduksi).
    """
    event = (event_type or "").strip().lower()
    material = bool(game.get("customizable_from_material"))
    social = bool(game.get("team_based")) or game.get("mechanic_primary") == "social_deduction"
    calm = int(game.get("physical_intensity", 0)) == 0
    if event in _MATERIAL_EVENTS:
        score = 1.0 if material else 0.4
        if game.get("ai_assisted") and topic:
            score = min(1.0, score + 0.1)
        return score * (1.0 if calm else 0.8)
    if event == "arisan":
        return 1.0 if social else 0.6
    return 0.7


def profile_fit(game: dict, players: int, minutes: int, event_type: str,
                topic: str = "") -> dict[str, float]:
    p = players_fit(game, players)
    d = duration_fit(game, minutes)
    e = event_fit(game, event_type, topic)
    return {"pemain": p, "durasi": round(d, 3), "acara": round(e, 3),
            "total": round((p + d + e) / 3, 4)}


def final_score(base: float, fit: dict[str, float] | None) -> float:
    if fit is None:
        return round(float(base), 4)
    score = W_BASE * base + W_FIT * fit["total"]
    if fit["pemain"] == 0.0:
        score *= OUT_OF_RANGE_PENALTY
    return round(float(min(1.0, max(0.0, score))), 4)


def is_finite(x) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False
