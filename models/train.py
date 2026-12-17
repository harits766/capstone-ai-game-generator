"""Latih ulang semua model ML dan tulis artefak ke models/artifacts/.

    python -m models.train

Hasil:
- trend_model.joblib   : model tren terpilih per sinyal (wiki_log, gtrends)
- appeal_model.joblib  : model daya tarik BGG (untuk skor game custom saat app jalan)
- library_scores.csv   : skor dasar 5 game library minggu terakhir
- model_report.json    : metrik semua model + baseline, dibaca halaman Model

Jalankan lagi tiap data tren di-refresh Data Engineer (tiap Senin).
"""
from __future__ import annotations

import json
from datetime import date

import joblib
import pandas as pd

from models import appeal, common, feedback, scoring, trend


def build_report(signals: dict[str, trend.SignalResult], ap: appeal.AppealResult,
                 panel: pd.DataFrame) -> dict:
    trend_rows = []
    for res in signals.values():
        for r in res.rows:
            trend_rows.append({k: r[k] for k in (
                "model", "sinyal", "MAE", "akurasi_arah", f"precision_at_{trend.TOP_K}",
                "roc_auc_arah", "dipakai")})
    wiki = signals["wiki_log"]
    chosen = next(r for r in wiki.rows if r["dipakai"])
    naive = next(r for r in wiki.rows if r["model"] == trend.BASELINE_NAIVE)
    best_ap = next(r for r in ap.rows if r["dipakai"])
    base_ap = next(r for r in ap.rows if r["model"] == appeal.BASELINE)
    return {
        # --- bentuk yang dibaca ui/model.py (lihat MISSING.md bagian ML) ---
        "trend_model": {
            "models": trend_rows,
            # Library cuma 5 game, jadi Precision@10 tidak bermakna: dipakai Precision@3
            # (dari 3 seri yang diprediksi paling naik, berapa yang benar naik) per minggu test.
            "precision_at_3": chosen[f"precision_at_{trend.TOP_K}"],
        },
        "appeal_model": {
            "model": best_ap["model"],
            "ROC-AUC": best_ap["ROC-AUC"],
            "cv_ROC-AUC": best_ap["cv_ROC-AUC"],
            "baseline_ROC-AUC": base_ap["ROC-AUC"],
            "data": f"BoardGameGeek ({ap.n_games} game party)",
            "target": f"disukai = rating rata-rata >= {ap.threshold:.2f} (median data latih)",
        },
        "updated": date.today().isoformat(),
        # --- detail untuk laporan ---
        "details": {
            "data_weeks": [str(panel["week_start"].min().date()),
                           str(panel["week_start"].max().date())],
            "n_series": int(panel["game_id"].nunique()),
            "split_rule": common.feature_spec()["trend_panel.csv"]["split_rule"],
            "trend_selection": ("model wajib mengalahkan baseline naif di MAE valid; dari yang lolos, "
                                "MAE valid terkecil di antara akurasi arah valid "
                                f">= {trend.TARGET_DIRECTION:.0%}; tidak ada yang mengalahkan naif "
                                "-> pakai baseline naif"),
            "trend_chosen": {s: r.best for s, r in signals.items()},
            "trend_test_mae_gain_vs_naive": round(1 - chosen["MAE"] / naive["MAE"], 3)
            if naive["MAE"] else 0.0,
            "trend_n_rows": {s: r.n_rows for s, r in signals.items()},
            "trend_test_weeks": wiki.test_weeks,
            "trend_valid_scores": [
                {k: v for k, v in r.items() if k.startswith("valid_") or k in ("model", "sinyal")}
                for res in signals.values() for r in res.rows],
            "appeal_models": ap.rows,
            "appeal_library_scores": ap.library_scores,
            "score_weights": {"tren": scoring.W_TREND, "daya_tarik": scoring.W_APPEAL,
                              "dasar": scoring.W_BASE, "kecocokan_acara": scoring.W_FIT,
                              "penalti_pemain_di_luar_batas": scoring.OUT_OF_RANGE_PENALTY},
        },
    }


def load_feedback(path=None) -> pd.DataFrame | None:
    """feedback.csv lokal (app/admin) atau hasil `git show origin/data:feedback.csv` di workflow."""
    from core import feedback as core_feedback

    p = path or core_feedback.LOCAL_PATH
    if not p.exists():
        return None
    try:
        df = pd.read_csv(p)
    except Exception:
        return None
    need = {"game_id", "tepat", "seru", "main_lagi"}
    if not need.issubset(df.columns):
        return None
    df = df.dropna(subset=list(need))
    df["main_lagi"] = df["main_lagi"].astype(str).str.lower().isin(["1", "true", "ya", "1.0"]).astype(float)
    return df


def train_feedback(scores: pd.DataFrame, path=None) -> dict:
    model_scores = {str(r.game_id): float(r.base_score) for r in scores.itertuples()}
    return feedback.train(load_feedback(path), model_scores, trained_at=str(date.today()))


def main() -> dict:
    common.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    panel = trend.load_panel()
    signals = {s: trend.train_signal(panel, s) for s in trend.SIGNALS}
    for s, r in signals.items():
        row = next(x for x in r.rows if x["dipakai"])
        print(f"[tren {s}] {r.best}: MAE {row['MAE']} · arah {row['akurasi_arah']} · "
              f"P@3 {row[f'precision_at_{trend.TOP_K}']}")
    ap = appeal.train()
    best = next(x for x in ap.rows if x["dipakai"])
    print(f"[daya tarik] {ap.best}: ROC-AUC {best['ROC-AUC']} (CV {best['cv_ROC-AUC']})")

    models_by_signal = {s: r.model for s, r in signals.items()}
    joblib.dump({"models": models_by_signal, "features": trend.feature_cols(),
                 "chosen": {s: r.best for s, r in signals.items()}}, common.TREND_MODEL, compress=3)
    joblib.dump({"model": ap.model, "features": appeal.feature_cols(),
                 "threshold": ap.threshold, "name": ap.best}, common.APPEAL_MODEL, compress=3)

    latest = trend.predict_next(models_by_signal, trend.latest_rows(panel))
    scores = scoring.library_base_scores(latest, ap.library_scores)
    scores.to_csv(common.LIBRARY_SCORES, index=False)
    print(scores[["rank", "game_id", "trend_score", "appeal_score", "base_score"]]
          .to_string(index=False))

    fb_model = train_feedback(scores)
    common.FEEDBACK_MODEL.write_text(json.dumps(fb_model, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[feedback] {fb_model['status']} · {fb_model['n_total']} feedback · "
          f"Spearman model vs kepuasan {fb_model['spearman_model_vs_kepuasan']}")

    report = build_report(signals, ap, panel)
    report["feedback_model"] = {k: fb_model[k] for k in (
        "status", "n_total", "prior", "spearman_model_vs_kepuasan", "trained_at")}
    common.MODEL_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                   encoding="utf-8")
    return report


if __name__ == "__main__":
    main()
