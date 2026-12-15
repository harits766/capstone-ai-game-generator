"""Data tren dari Data Engineer: data_engineering/data/features/trend_panel.csv.

Hanya membaca dan meringkas. Tidak ada angka buatan dan tidak ada ranking:
skor/ranking tetap milik ML Engineer. Hanya game dengan role=library yang
dipakai (5 game library); seri role=context cuma bahan latih model.
Tidak boleh import streamlit.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from engine import library as game_library

TREND_PANEL_PATH = (Path(__file__).resolve().parent.parent
                    / "data_engineering" / "data" / "features" / "trend_panel.csv")

METRICS = {
    "wiki_views": "Wikipedia Pageviews (kunjungan artikel per minggu)",
    "gtrends": "Google Trends Indonesia (indeks, 100 = rata-rata minat Kahoot)",
}


@dataclass(frozen=True)
class TrendRow:
    game_id: str
    title: str
    week: str
    wiki_views: float
    wiki_change_pct: float | None  # perubahan vs minggu sebelumnya
    gtrends: float


def _read(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            return [r for r in csv.DictReader(fh) if r.get("role") == "library"]
    except OSError:
        return []


def _titles() -> dict[str, str]:
    return {g.game_id: g.name for g in game_library.load_library()}


def available(path: Path | None = None) -> bool:
    return bool(_read(path or TREND_PANEL_PATH))


def weekly_series(metric: str = "wiki_views",
                  path: Path | None = None) -> dict[str, list[tuple[str, float]]]:
    """{judul game: [(tanggal ISO awal minggu, nilai), ...]} untuk 5 game library."""
    if metric not in METRICS:
        raise ValueError(f"Metrik tidak dikenal: {metric}")
    titles = _titles()
    series: dict[str, list[tuple[str, float]]] = {}
    for row in _read(path or TREND_PANEL_PATH):
        try:
            value = float(row[metric])
        except (KeyError, ValueError):
            continue
        title = titles.get(row["game_id"], row["game_id"])
        series.setdefault(title, []).append((row["week_start"], value))
    for points in series.values():
        points.sort(key=lambda p: p[0])
    return series


def latest_summary(path: Path | None = None) -> list[TrendRow]:
    """Minggu terakhir tiap game library + perubahan Wikipedia vs minggu sebelumnya."""
    titles = _titles()
    by_game: dict[str, list[dict[str, str]]] = {}
    for row in _read(path or TREND_PANEL_PATH):
        by_game.setdefault(row["game_id"], []).append(row)
    out: list[TrendRow] = []
    for game_id, rows in by_game.items():
        rows.sort(key=lambda r: r["week_start"])
        last = rows[-1]
        try:
            wiki = float(last["wiki_views"])
            gt = float(last["gtrends"])
        except (KeyError, ValueError):
            continue
        change = None
        if len(rows) > 1:
            try:
                prev = float(rows[-2]["wiki_views"])
                change = (wiki - prev) / prev * 100 if prev else None
            except (KeyError, ValueError):
                change = None
        out.append(TrendRow(game_id, titles.get(game_id, game_id), last["week_start"],
                            wiki, change, gt))
    order = {gid: i for i, gid in enumerate(titles)}
    out.sort(key=lambda r: order.get(r.game_id, 99))
    return out
