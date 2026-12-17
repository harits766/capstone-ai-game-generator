"""Monitoring model & rekomendasi untuk dashboard admin: ambang batas + alert + saran tindakan.

Sumber angka (tidak ada yang dikarang):
- models/artifacts/model_report.json   : metrik test model tren & daya tarik
- data_engineering/.../trend_panel.csv  : data tren asli (data drift, model drift, kesegaran data)
- models/artifacts/trend_model.joblib   : model tren untuk menghitung error minggu-minggu terakhir
- feedback pengguna (core.feedback)     : akurasi rekomendasi, seru, mau main lagi
Tidak boleh import streamlit.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from models import common, feedback

# Ambang batas (diputuskan App/ML 17 Des; ubah di sini kalau tim sepakat angka lain).
THRESHOLDS: dict[str, dict[str, Any]] = {
    "akurasi_rekomendasi": {"min": 0.60, "label": "Akurasi rekomendasi (feedback 'tepat' >= 4/5)"},
    "akurasi_top3": {"min": 0.60, "label": "Akurasi rekomendasi untuk game Top-3 ML"},
    "seru": {"min": 3.5, "label": "Rata-rata skor seru per game (1-5)"},
    "main_lagi": {"min": 0.50, "label": "Persentase 'mau main lagi' per game"},
    "precision_at_3": {"min": 0.50, "label": "Precision@3 model tren (test)"},
    "gain_vs_naive": {"min": 0.0, "label": "MAE model lebih baik dari baseline naif (%)"},
    "roc_auc_appeal": {"min": 0.70, "label": "ROC-AUC model daya tarik (BGG)"},
    "smd_data_drift": {"max": 1.0, "warn": 0.5,
                       "label": "Data drift: selisih rata-rata terstandar train vs 8 minggu terakhir (per game)"},
    "mae_ratio_model_drift": {"max": 1.50, "warn": 1.20, "label": "MAE 8 minggu terakhir / MAE test"},
    "data_age_days": {"max": 14, "label": "Umur data tren terbaru (hari)"},
    "min_feedback": {"min": 10, "label": "Minimal feedback sebelum alert feedback dihitung"},
    "min_feedback_game": {"min": 5, "label": "Minimal feedback per game"},
}
RECENT_WEEKS = 8
LEVELS = {"merah": 0, "kuning": 1, "info": 2}


@dataclass
class Alert:
    level: str  # merah / kuning / info
    judul: str
    detail: str
    saran: str
    metrik: dict[str, Any] = field(default_factory=dict)


def _t(name: str, key: str):
    return THRESHOLDS[name][key]


# ------------------------------------------------------------------ data & model drift
def data_drift(panel: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Data drift per sinyal: selisih rata-rata terstandar (SMD) tiap game library,
    periode train vs RECENT_WEEKS minggu terakhir: |mean_baru - mean_train| / std_train.
    Dipilih SMD (bukan PSI) karena 8 minggu x 5 game terlalu sedikit untuk histogram PSI.
    """
    lib = panel[panel["role"] == "library"]
    weeks = sorted(lib["week_start"].unique())[-RECENT_WEEKS:]
    out: dict[str, dict[str, Any]] = {}
    for col in ("wiki_log", "gtrends"):
        per_game: dict[str, float] = {}
        for gid, d in lib.groupby("game_id"):
            train = d.loc[d["split"] == "train", col].dropna()
            recent = d.loc[d["week_start"].isin(weeks), col].dropna()
            if len(train) < 4 or recent.empty:
                continue
            std = float(train.std()) or 1.0
            per_game[str(gid)] = round(abs(float(recent.mean()) - float(train.mean())) / std, 2)
        worst = max(per_game, key=per_game.get) if per_game else None
        out[col] = {"max": per_game.get(worst, 0.0) if worst else 0.0, "game": worst, "per_game": per_game}
    return out


def model_drift(panel: pd.DataFrame, report: dict) -> dict[str, float] | None:
    """MAE model tren di RECENT_WEEKS minggu terakhir (target sudah ada) dibanding MAE test."""
    try:
        import joblib

        from models import trend

        bundle = joblib.load(common.TREND_MODEL)
        model = bundle["models"].get("wiki_log")
        chosen = bundle["chosen"].get("wiki_log")
    except Exception:
        return None
    d = trend.training_frame(panel, "wiki_log")
    weeks = sorted(d["week_start"].unique())[-RECENT_WEEKS:]
    d = d[d["week_start"].isin(weeks)]
    if d.empty:
        return None
    delta = model.predict(trend.X(d)) if model is not None else np.zeros(len(d))
    recent_mae = float(np.mean(np.abs(d["wiki_log"].to_numpy() + delta - d["target_wiki_log_next"].to_numpy())))
    test_mae = next((m["MAE"] for m in report.get("trend_model", {}).get("models", [])
                     if m.get("model") == chosen and "Wikipedia" in m.get("sinyal", "")), None)
    if not test_mae:
        return None
    return {"recent_mae": round(recent_mae, 4), "test_mae": float(test_mae),
            "ratio": round(recent_mae / float(test_mae), 3), "weeks": len(weeks)}


# ------------------------------------------------------------------ evaluasi
def _load_report() -> dict:
    try:
        return json.loads(common.MODEL_REPORT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _load_panel() -> pd.DataFrame | None:
    try:
        from models import trend

        return trend.load_panel()
    except Exception:
        return None


def evaluate(fb: pd.DataFrame | None = None, report: dict | None = None,
             panel: pd.DataFrame | None = None, today: pd.Timestamp | None = None) -> dict[str, Any]:
    """Semua metrik + daftar alert, untuk halaman admin."""
    report = _load_report() if report is None else report
    panel = _load_panel() if panel is None else panel
    today = pd.Timestamp.today().normalize() if today is None else today
    fb = fb if fb is not None else pd.DataFrame(columns=["game_id", "tepat", "seru", "main_lagi", "rec_rank"])
    alerts: list[Alert] = []
    metrics: dict[str, Any] = {}

    # --- model (report) ---
    tm = report.get("trend_model", {})
    p3 = tm.get("precision_at_3")
    gain = report.get("details", {}).get("trend_test_mae_gain_vs_naive")
    auc = report.get("appeal_model", {}).get("ROC-AUC")
    metrics.update(precision_at_3=p3, gain_vs_naive=gain, roc_auc_appeal=auc)
    if p3 is not None and p3 < _t("precision_at_3", "min"):
        alerts.append(Alert("merah", "Precision@3 model tren di bawah ambang",
                            f"P@3 test {p3} < {_t('precision_at_3', 'min')}.",
                            "Retrain dengan data terbaru (`python -m models.train`) atau coba fitur/model lain.",
                            {"precision_at_3": p3}))
    if gain is not None and float(gain) <= _t("gain_vs_naive", "min"):
        alerts.append(Alert("merah", "Model tren tidak mengalahkan baseline naif",
                            f"Perbaikan MAE vs naif {gain}.",
                            "Pakai baseline naif sementara dan retrain dengan data terbaru.", {"gain": gain}))
    if auc is not None and auc < _t("roc_auc_appeal", "min"):
        alerts.append(Alert("kuning", "Model daya tarik lemah", f"ROC-AUC {auc} < {_t('roc_auc_appeal', 'min')}.",
                            "Tambah fitur BGG atau perbarui data BGG.", {"roc_auc": auc}))

    # --- data & model drift ---
    if panel is not None and not panel.empty:
        last_week = pd.Timestamp(panel["week_start"].max())
        age = int((today - last_week).days)
        metrics["data_age_days"] = age
        metrics["last_week"] = str(last_week.date())
        if age > _t("data_age_days", "max"):
            alerts.append(Alert("kuning", "Data tren sudah basi",
                                f"Minggu data terakhir {last_week.date()} ({age} hari lalu).",
                                "Jalankan workflow refresh data (Data Engineer) lalu retrain model.",
                                {"umur_hari": age}))
        drift = data_drift(panel)
        metrics["data_drift"] = drift
        names = {"wiki_log": "Wikipedia", "gtrends": "Google Trends"}
        for col, info in drift.items():
            value, game = info["max"], info["game"]
            if value > _t("smd_data_drift", "max"):
                alerts.append(Alert("merah", f"Data drift: {names[col]} {game}",
                                    f"Rata-rata 8 minggu terakhir bergeser {value} std dari data latih "
                                    f"(ambang {_t('smd_data_drift', 'max')}).",
                                    "Retrain model dengan data terbaru (geser split train/valid/test ke minggu terbaru).",
                                    info))
            elif value > _t("smd_data_drift", "warn"):
                alerts.append(Alert("kuning", f"Data {names[col]} mulai bergeser ({game})",
                                    f"Geser {value} std (ambang waspada {_t('smd_data_drift', 'warn')}).",
                                    "Pantau minggu depan; siapkan retrain bila naik terus.", info))
        md = model_drift(panel, report)
        metrics["model_drift"] = md
        if md:
            if md["ratio"] > _t("mae_ratio_model_drift", "max"):
                alerts.append(Alert("merah", "Model drift: error model naik",
                                    f"MAE {md['weeks']} minggu terakhir {md['recent_mae']} = {md['ratio']}x MAE test.",
                                    "Retrain model tren dengan data terbaru.", md))
            elif md["ratio"] > _t("mae_ratio_model_drift", "warn"):
                alerts.append(Alert("kuning", "Error model mulai naik",
                                    f"MAE terakhir {md['ratio']}x MAE test.", "Pantau; retrain bila terus naik.", md))

    # --- feedback pengguna ---
    n = int(len(fb))
    metrics["feedback_n"] = n
    games = feedback.per_game(fb) if n else {}
    metrics["feedback_per_game"] = games
    if n:
        acc = float((fb["tepat"] >= feedback.GOOD_FIT).mean())
        metrics["akurasi_rekomendasi"] = round(acc, 2)
        top = fb[(fb["rec_rank"] >= 1) & (fb["rec_rank"] <= 3)]
        acc_top = float((top["tepat"] >= feedback.GOOD_FIT).mean()) if len(top) else None
        metrics["akurasi_top3"] = None if acc_top is None else round(acc_top, 2)
        if n >= _t("min_feedback", "min"):
            if acc < _t("akurasi_rekomendasi", "min"):
                alerts.append(Alert("merah", "Rekomendasi sering dianggap kurang tepat",
                                    f"Hanya {acc:.0%} feedback menilai game tepat (ambang "
                                    f"{_t('akurasi_rekomendasi', 'min'):.0%}).",
                                    "Naikkan bobot kecocokan acara di ranking atau tambah fitur acara ke model.",
                                    {"akurasi": round(acc, 2)}))
            if acc_top is not None and len(top) >= _t("min_feedback", "min") and acc_top < _t("akurasi_top3", "min"):
                alerts.append(Alert("kuning", "Game Top-3 ML kurang tepat menurut pengguna",
                                    f"Akurasi game Top-3 {acc_top:.0%}.",
                                    "Retrain: masukkan feedback sebagai label tambahan ranking.", {"akurasi_top3": acc_top}))
        else:
            alerts.append(Alert("info", "Feedback belum cukup",
                                f"Baru {n} feedback (perlu {_t('min_feedback', 'min')} untuk alert akurasi).",
                                "Minta host & peserta isi feedback di akhir game.", {"n": n}))
        weak = [g for g, s in games.items() if s["n"] >= _t("min_feedback_game", "min")
                and (s["seru"] < _t("seru", "min") or s["main_lagi"] < _t("main_lagi", "min"))]
        for g in weak:
            s = games[g]
            alerts.append(Alert("kuning", f"{s['judul']} kurang seru menurut pengguna",
                                f"Seru {s['seru']}/5, mau main lagi {s['main_lagi']:.0%} dari {s['n']} feedback.",
                                "Perbaiki konten/aturan game ini atau ganti dengan game library baru.", s))
        custom_share = float((fb.get("is_custom", pd.Series(dtype=int)) == 1).mean()) if n else 0.0
        if len(weak) >= 2 or (n >= _t("min_feedback", "min") and custom_share >= 0.3):
            alerts.append(Alert("kuning", "Saran: tambah game library baru",
                                f"{len(weak)} game di bawah ambang seru/main lagi, game custom dipakai "
                                f"{custom_share:.0%} dari sesi.",
                                "Ambil game custom yang paling disukai atau kandidat dari data tren (Data Engineer) "
                                "lalu jadikan game library ke-6.", {"game_lemah": weak, "porsi_custom": custom_share}))
    else:
        alerts.append(Alert("info", "Belum ada feedback pengguna",
                            "Akurasi rekomendasi dari pengguna belum bisa dihitung.",
                            "Feedback muncul di HP peserta & layar host saat game selesai.", {}))

    alerts.sort(key=lambda a: LEVELS.get(a.level, 9))
    return {"metrics": metrics, "alerts": alerts, "thresholds": THRESHOLDS}
