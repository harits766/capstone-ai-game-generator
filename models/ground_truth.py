"""Ground truth library (port dari core/ground_truth.py versi solo).

Satu acuan isi & urutan 5 game library tiap minggu:
1. urutan aktual per minggu = momentum minat Wikipedia (log views minggu depan - rata-rata 4 minggu)
2. bandingkan Top-3 minggu ini dengan minggu lalu -> overlap 0-3, verdict STABIL / BERUBAH
3. backtest model tren di periode TEST (Precision@3 dari models/artifacts/model_report.json)
4. cek integritas: 5 game library, data DE ada, skor library ada
Hanya membaca file data/artefak, tidak mengarang angka. Tidak boleh import streamlit.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PANEL = ROOT / "data_engineering" / "data" / "features" / "trend_panel.csv"
REPORT = ROOT / "models" / "artifacts" / "model_report.json"
SCORES = ROOT / "models" / "artifacts" / "library_scores.csv"
TOP_K = 3
STABLE_OVERLAP = 2  # Top-3 dianggap STABIL bila minimal 2 game sama dengan minggu lalu


def weekly_top(panel: pd.DataFrame | None = None, weeks: int = 12) -> pd.DataFrame:
    """Top-3 library per minggu (momentum Wikipedia aktual) + overlap dengan minggu sebelumnya."""
    if panel is None:
        if not PANEL.exists():
            return pd.DataFrame()
        panel = pd.read_csv(PANEL)
    lib = panel[panel["role"] == "library"].dropna(subset=["wiki_log", "wiki_log_roll4"]).copy()
    if lib.empty:
        return pd.DataFrame()
    lib["momentum"] = lib["wiki_log"] - lib["wiki_log_roll4"]
    rows: list[dict[str, Any]] = []
    prev: set[str] | None = None
    for week, g in lib.sort_values("week_start").groupby("week_start"):
        top = list(g.nlargest(TOP_K, "momentum")["game_id"])
        overlap = len(prev & set(top)) if prev is not None else None
        rows.append({"minggu": week, "top3": ", ".join(top), "overlap": overlap,
                     "verdict": ("-" if overlap is None else "STABIL" if overlap >= STABLE_OVERLAP else "BERUBAH")})
        prev = set(top)
    out = pd.DataFrame(rows).tail(weeks).reset_index(drop=True)
    out["overlap"] = out["overlap"].astype("Int64")
    return out


def snapshot() -> dict[str, Any]:
    """Ringkasan ground truth terbaru untuk halaman admin dan GROUND_TRUTH.md."""
    weeks = weekly_top()
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    scores = pd.read_csv(SCORES) if SCORES.exists() else pd.DataFrame()
    last = weeks.iloc[-1].to_dict() if len(weeks) else {}
    if last.get("overlap") is not None and pd.notna(last["overlap"]):
        last["overlap"] = int(last["overlap"])
    checks = {
        "data DE (trend_panel.csv) ada": PANEL.exists(),
        "skor library (library_scores.csv) ada": SCORES.exists(),
        "5 game library di skor": len(scores) == 5 if len(scores) else False,
        "model_report.json ada": bool(report),
    }
    return {
        "week": last.get("minggu", "-"),
        "top3": last.get("top3", "-"),
        "overlap": last.get("overlap"),
        "verdict": last.get("verdict", "-"),
        "precision_at_3": (report.get("trend_model") or {}).get("precision_at_3"),
        "ranking": scores.to_dict("records") if len(scores) else [],
        "checks": checks,
        "integrity_ok": all(checks.values()),
        "weeks": weeks,
    }


def to_markdown(snap: dict[str, Any]) -> str:
    lines = ["# GROUND TRUTH · library 5 game", "",
             f"- Minggu data terakhir: **{snap['week']}**",
             f"- Top-3 aktual (momentum Wikipedia): **{snap['top3']}**",
             f"- Overlap Top-3 dengan minggu lalu: **{snap['overlap']}/3** → **{snap['verdict']}**",
             f"- Backtest model tren (Precision@3, periode test): **{snap['precision_at_3']}**", "",
             "## Integritas"]
    lines += [f"- {'✅' if ok else '❌'} {name}" for name, ok in snap["checks"].items()]
    if snap["ranking"]:
        lines += ["", "## Urutan library sekarang (models/artifacts/library_scores.csv)"]
        for i, r in enumerate(snap["ranking"], start=1):
            lines.append(f"{i}. {r.get('name', r.get('game_id'))} · skor {r.get('base_score', r.get('score', '-'))}")
    return "\n".join(lines) + "\n"
