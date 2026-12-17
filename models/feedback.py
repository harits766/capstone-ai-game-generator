"""Feedback pengguna -> skor kepuasan -> ikut ranking library (bagian ML).

Skor kepuasan per game (0..1) = rata-rata dari:
  (tepat - 1) / 4, (seru - 1) / 4, persentase "mau main lagi".
Skor ini dicampur ke skor dasar model (tren + daya tarik):
  skor_akhir = (1 - w) * skor_model + w * kepuasan,  w = MAX_WEIGHT * n / (n + HALF_N)
Jadi bobot feedback naik pelan sesuai jumlah feedback (n): 1-2 feedback hampir tidak
menggeser ranking, 20 feedback = bobot 10%, makin banyak mendekati 20%.

Retrain (`python -m models.train`, tiap Senin + tombol di admin) juga MELATIH model feedback
dari feedback.csv (train()):
- kepuasan per game di-shrink ke rata-rata semua game (empirical Bayes, kekuatan prior
  PRIOR_K feedback), jadi 2-3 rating ekstrem tidak bisa melempar satu game ke atas/bawah;
- game dengan feedback < MIN_PER_GAME tidak dipakai, model aktif kalau total >= MIN_TOTAL;
- korelasi Spearman skor model vs kepuasan pengguna dicatat (apakah ranking ML sejalan
  dengan penilaian pengguna).
Hasilnya artefak feedback_model.json yang dibaca ranking walaupun feedback live tidak terbaca.
Tidak boleh import streamlit.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

MAX_WEIGHT = 0.20
HALF_N = 20
GOOD_FIT = 4  # tepat >= 4 dari 5 dihitung "rekomendasi tepat"
PRIOR_K = 10  # kekuatan prior shrinkage (setara 10 feedback rata-rata)
MIN_PER_GAME = 5  # minimal feedback per game agar dipakai model hasil retrain
MIN_TOTAL = 10  # minimal total feedback agar model feedback aktif


def weight(n: int) -> float:
    n = max(0, int(n))
    return round(MAX_WEIGHT * n / (n + HALF_N), 4)


def _satisfaction(g: pd.DataFrame) -> float:
    tepat, seru, lagi = g["tepat"].astype(float), g["seru"].astype(float), g["main_lagi"].astype(float)
    return float(((tepat.mean() - 1) / 4 + (seru.mean() - 1) / 4 + lagi.mean()) / 3)


def shrink(raw: float, n: int, prior: float | None) -> float:
    """Kepuasan yang ditarik ke prior: (n * mentah + K * prior) / (n + K)."""
    if prior is None:
        return raw
    return (n * raw + PRIOR_K * prior) / (n + PRIOR_K)


def per_game(df: pd.DataFrame, prior: float | None = None) -> dict[str, dict[str, Any]]:
    """Ringkasan feedback per game_id. Dengan prior (hasil retrain), kepuasan di-shrink."""
    if df is None or df.empty:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for gid, g in df.groupby("game_id"):
        tepat, seru, lagi = g["tepat"].astype(float), g["seru"].astype(float), g["main_lagi"].astype(float)
        raw = _satisfaction(g)
        satisfaction = shrink(raw, len(g), prior)
        out[str(gid)] = {
            "n": int(len(g)),
            "tepat": round(float(tepat.mean()), 2),
            "seru": round(float(seru.mean()), 2),
            "main_lagi": round(float(lagi.mean()), 2),
            "akurasi": round(float((tepat >= GOOD_FIT).mean()), 2),
            "kepuasan": round(float(satisfaction), 4),
            "kepuasan_mentah": round(raw, 4),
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


def train(df: pd.DataFrame | None, model_scores: dict[str, float],
          trained_at: str = "") -> dict[str, Any]:
    """Latih model feedback dari feedback.csv (dipanggil models.train). Hanya game library."""
    lib = pd.DataFrame() if df is None or df.empty else df[df["game_id"].isin(list(model_scores))]
    n_total = int(len(lib))
    base = {"trained_at": trained_at, "n_total": n_total, "prior_k": PRIOR_K,
            "min_per_game": MIN_PER_GAME, "min_total": MIN_TOTAL, "per_game": {},
            "prior": None, "spearman_model_vs_kepuasan": None}
    if n_total < MIN_TOTAL:
        return {**base, "status": f"belum aktif: {n_total}/{MIN_TOTAL} feedback game library"}
    prior = round(_satisfaction(lib), 4)
    games = {gid: s for gid, s in per_game(lib, prior).items() if s["n"] >= MIN_PER_GAME}
    rho = None
    if len(games) >= 3:
        pair = pd.DataFrame({"model": [model_scores[g] for g in games],
                             "kepuasan": [s["kepuasan"] for s in games.values()]})
        val = pair["model"].rank().corr(pair["kepuasan"].rank())
        rho = None if pd.isna(val) else round(float(val), 3)
    status = "aktif" if games else f"belum aktif: belum ada game dengan >= {MIN_PER_GAME} feedback"
    return {**base, "status": status, "prior": prior, "per_game": games,
            "spearman_model_vs_kepuasan": rho}
