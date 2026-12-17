"""Model tren minat mingguan per game.

Input : data_engineering/data/features/trend_panel.csv (1 baris = 1 game x 1 minggu,
        10 seri: 5 game library + 5 game pembanding).
Target: nilai minggu depan untuk dua sinyal asli dari Data Engineer:
        - wiki_log = log(1 + Wikipedia pageviews), proksi minat global
        - gtrends  = Google Trends Indonesia, 100 = rata-rata minat "kahoot"

Model belajar SELISIH (nilai minggu depan - nilai minggu ini); prediksi = nilai
minggu ini + selisih. Split waktu memakai kolom `split` dari Data Engineer
(train < 4 Mei 2026 <= valid < 31 Agu 2026 <= test), jadi tidak ada kebocoran
dari masa depan.

Pembanding: 2 baseline (naif = minggu ini, rata-rata 4 minggu) + 5 model
(Ridge, Huber, Random Forest, HistGradientBoosting, MLP). Model dipilih dari
data VALID, dilatih ulang di train+valid, lalu dinilai SEKALI di TEST.
Tidak boleh import streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from models import common

SIGNALS: dict[str, dict[str, str]] = {
    "wiki_log": {"target": "target_wiki_log_next", "up": "target_wiki_log_up_next",
                 "roll": "wiki_log_roll4", "label": "Wikipedia (log views)"},
    "gtrends": {"target": "target_gtrends_next", "up": "target_gtrends_up_next",
                "roll": "gtrends_roll4", "label": "Google Trends ID"},
}
BASELINE_NAIVE = "Baseline naif (= minggu ini)"
BASELINE_ROLL = "Baseline rata-rata 4 minggu"
TARGET_DIRECTION = 0.50  # akurasi arah minimal agar model dipakai (di atas lempar koin)
TOP_K = 3  # Precision@3: library cuma 5 game, jadi @10 tidak bermakna


def feature_cols() -> list[str]:
    """Kolom fitur numerik dari feature_spec.json + penanda game library."""
    return list(common.feature_spec()["trend_panel.csv"]["numeric"]) + ["is_library"]


def load_panel(path=None) -> pd.DataFrame:
    p = pd.read_csv(path or common.TREND_PANEL, parse_dates=["week_start"])
    p["is_library"] = (p["role"] == "library").astype(int)
    return p.sort_values(["game_id", "week_start"]).reset_index(drop=True)


def training_frame(panel: pd.DataFrame, signal: str) -> pd.DataFrame:
    """Baris dengan lag lengkap dan target ada. Kolom `delta` = target - minggu ini."""
    t = SIGNALS[signal]["target"]
    need = [c for c in feature_cols() if c.endswith("lag4")] + [t]
    d = panel.dropna(subset=need).copy()
    d["delta"] = d[t] - d[signal]
    return d


def latest_rows(panel: pd.DataFrame) -> pd.DataFrame:
    """Minggu terakhir tiap seri (target belum ada): dasar prediksi minggu depan."""
    last = panel.groupby("game_id")["week_start"].transform("max")
    return panel[panel["week_start"] == last].copy()


def X(df: pd.DataFrame) -> pd.DataFrame:
    return df[feature_cols()].fillna(0.0)


def candidates() -> dict:
    """5 model kandidat. Dibuat ulang tiap dipanggil supaya fit tidak saling menimpa."""
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import HuberRegressor, Ridge
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    s = common.SEED
    return {
        "Ridge Regression": make_pipeline(StandardScaler(), Ridge(alpha=3.0)),
        "Huber Regression": make_pipeline(StandardScaler(),
                                          HuberRegressor(alpha=1e-3, max_iter=2000)),
        "Random Forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=5,
                                               max_features=0.5, random_state=s, n_jobs=-1),
        "Gradient Boosting (HistGB)": HistGradientBoostingRegressor(
            max_iter=250, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=15,
            l2_regularization=1.0, random_state=s),
        "MLP (Neural Net)": make_pipeline(StandardScaler(), MLPRegressor(
            hidden_layer_sizes=(32, 16), alpha=1e-2, max_iter=2000, early_stopping=True,
            random_state=s)),
    }


def precision_at_k(df: pd.DataFrame, delta_pred: np.ndarray, up_col: str, k: int = TOP_K) -> float:
    """Rata-rata per minggu: dari k seri yang diprediksi paling naik, berapa porsi yang benar naik."""
    d = df[["week_start", up_col]].copy()
    d["pred"] = delta_pred
    hits = []
    for _, week in d.groupby("week_start"):
        if len(week) < k:
            continue
        top = week.nlargest(k, "pred")
        hits.append(float(top[up_col].astype(int).mean()))
    return float(np.mean(hits)) if hits else 0.0


def evaluate(df: pd.DataFrame, signal: str, pred_next: np.ndarray) -> dict:
    """MAE, akurasi arah (naik/turun), ROC-AUC arah, Precision@3."""
    from sklearn.metrics import mean_absolute_error, roc_auc_score

    meta = SIGNALS[signal]
    true = df[meta["target"]].to_numpy()
    cur = df[signal].to_numpy()
    delta = pred_next - cur
    actual_up = df[meta["up"]].astype(int).to_numpy() == 1
    try:
        auc = (roc_auc_score(actual_up, delta)
               if len(set(actual_up)) > 1 and np.ptp(delta) > 0 else 0.5)
    except ValueError:
        auc = 0.5
    return {
        "MAE": round(float(mean_absolute_error(true, pred_next)), 4),
        "akurasi_arah": round(float(np.mean((delta > 0) == actual_up)), 3),
        "roc_auc_arah": round(float(auc), 3),
        f"precision_at_{TOP_K}": round(precision_at_k(df, delta, meta["up"]), 3),
    }


@dataclass
class SignalResult:
    signal: str
    rows: list[dict]
    best: str
    uses_naive: bool
    model: object | None  # dilatih di semua baris berlabel; None = baseline naif
    n_rows: dict[str, int]
    test_weeks: list[str]


def train_signal(panel: pd.DataFrame, signal: str) -> SignalResult:
    meta = SIGNALS[signal]
    d = training_frame(panel, signal)
    tr, va, te = (d[d["split"] == s] for s in ("train", "valid", "test"))
    trva = pd.concat([tr, va])
    rows: list[dict] = []
    for name, col in ((BASELINE_NAIVE, signal), (BASELINE_ROLL, meta["roll"])):
        v = evaluate(va, signal, va[col].fillna(va[signal]).to_numpy())
        t = evaluate(te, signal, te[col].fillna(te[signal]).to_numpy())
        rows.append(_row(name, signal, v, t))
    for name, model in candidates().items():
        model.fit(X(tr), tr["delta"])
        v = evaluate(va, signal, va[signal].to_numpy() + model.predict(X(va)))
        refit = candidates()[name]
        refit.fit(X(trva), trva["delta"])
        t = evaluate(te, signal, te[signal].to_numpy() + refit.predict(X(te)))
        rows.append(_row(name, signal, v, t))

    # Aturan pilih (di VALID saja, test tidak disentuh):
    # 1. Model wajib mengalahkan baseline naif di MAE valid (kalau tidak, buat apa model).
    # 2. Dari yang lolos, ranking butuh ARAH: ambil MAE valid terkecil di antara model
    #    dengan akurasi arah valid >= 50% (di atas lempar koin); kalau tidak ada, MAE
    #    valid terkecil dari yang lolos langkah 1.
    # 3. Kalau tidak ada model yang mengalahkan naif, pakai baseline naif (selisih = 0).
    res = pd.DataFrame(rows)
    models_only = res[~res["model"].str.startswith("Baseline")]
    naive = res.iloc[0]
    beat = models_only[models_only["valid_MAE"] < naive["valid_MAE"]]
    ok = beat[beat["valid_akurasi_arah"] >= TARGET_DIRECTION]
    pool = ok if len(ok) else beat
    uses_naive = not len(pool)
    best = None if uses_naive else pool.sort_values("valid_MAE").iloc[0]
    best_name = BASELINE_NAIVE if uses_naive else str(best["model"])
    final = None
    if not uses_naive:
        final = candidates()[best_name]
        final.fit(X(d), d["delta"])
    for r in rows:
        r["dipakai"] = r["model"] == best_name
    return SignalResult(
        signal=signal, rows=rows, best=best_name, uses_naive=uses_naive, model=final,
        n_rows={"train": len(tr), "valid": len(va), "test": len(te)},
        test_weeks=([str(te["week_start"].min().date()), str(te["week_start"].max().date())]
                    if len(te) else []),
    )


def _row(name: str, signal: str, valid: dict, test: dict) -> dict:
    row = {"model": name, "sinyal": SIGNALS[signal]["label"]}
    row.update({k: v for k, v in test.items()})  # kolom utama = skor TEST
    row.update({f"valid_{k}": v for k, v in valid.items()})
    return row


def predict_next(models_by_signal: dict, rows: pd.DataFrame) -> pd.DataFrame:
    """Tambah kolom pred_<sinyal>_next untuk baris minggu terakhir."""
    out = rows.copy()
    for signal, model in models_by_signal.items():
        delta = model.predict(X(out)) if model is not None else np.zeros(len(out))
        out[f"pred_{signal}_next"] = out[signal].to_numpy() + delta
    return out
