"""Cek kualitas data clean + features. Exit code 1 kalau ada cek yang gagal.

Jalankan:  python data_engineering/scripts/validate.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
FEAT = ROOT / "data" / "features"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), detail))


def main():
    games = pd.read_csv(CLEAN / "games.csv")
    events = pd.read_csv(CLEAN / "events.csv")
    plays = pd.read_csv(CLEAN / "plays.csv")
    fb = pd.read_csv(CLEAN / "feedback.csv")
    trends = pd.read_csv(CLEAN / "trends_weekly.csv")
    gf = pd.read_csv(FEAT / "game_features.csv")
    pf = pd.read_csv(FEAT / "play_features.csv")
    spec = json.loads((FEAT / "feature_spec.json").read_text())

    # kunci unik
    for df, key, n in [(games, "game_id", "games"), (events, "event_id", "events"), (plays, "play_id", "plays"),
                       (fb, "feedback_id", "feedback"), (gf, "game_id", "game_features"), (pf, "play_id", "play_features")]:
        check(f"{n}.{key} unik & ga kosong", df[key].notna().all() and df[key].is_unique)
    # integritas relasi
    check("plays.event_id ada di events", plays["event_id"].isin(events["event_id"]).all())
    check("plays.game_id ada di katalog", plays["game_id"].isin(games["game_id"]).all())
    check("feedback.play_id ada di plays", fb["play_id"].isin(plays["play_id"]).all())
    check("semua game punya data main", set(games["game_id"]) <= set(plays["game_id"]))
    # rentang nilai
    check("rating 1..5 / kosong", fb["rating"].dropna().between(1, 5).all())
    check("fun_score 1..5 / kosong", fb["fun_score"].dropna().between(1, 5).all())
    check("n_active <= n_players", (plays["n_active_players"] <= plays["n_players"]).all())
    check("active_ratio 0..1", plays["active_ratio"].between(0, 1).all())
    check("durasi > 0 / kosong", (plays["duration_seconds"].dropna() > 0).all())
    check("trend interest 0..100 tanpa kosong", trends["interest"].between(0, 100).all())
    check("players_min <= ideal_min <= ideal_max <= players_max",
          ((games.players_min <= games.players_ideal_min) & (games.players_ideal_min <= games.players_ideal_max) & (games.players_ideal_max <= games.players_max)).all())
    check("participation_expected 0..1", games["participation_expected"].between(0, 1).all())
    # timestamp
    check("started_at ke-parse semua", pd.to_datetime(plays["started_at"], errors="coerce").notna().all())
    # fitur
    cols = set(pf.columns)
    sp = spec["play_features.csv"]
    missing = [c for c in sp["numeric"] + sp["categorical"] + sp["target"] if c not in cols]
    check("kolom di feature_spec ada semua (play)", not missing, str(missing))
    check("ga ada fitur yang juga target", not (set(sp["numeric"]) & set(sp["target"])))
    check("split train/valid/test ada semua", set(pf["split"]) == {"train", "valid", "test"})
    d = pd.to_datetime(pf["event_date"])
    check("split urut waktu (train < valid < test)",
          d[pf.split == "train"].max() < d[pf.split == "valid"].min() and d[pf.split == "valid"].max() < d[pf.split == "test"].min())
    check("game_features 1 baris per game", len(gf) == len(games))
    check("engagement_score 0..1", gf["engagement_score"].between(0, 1).all())
    nn = pf[sp["numeric"]].isna().sum()
    check("fitur numerik play ga ada NaN", nn.sum() == 0, nn[nn > 0].to_dict().__str__())

    w = max(len(r[0]) for r in results)
    for name, ok, detail in results:
        print(f"{'✅' if ok else '❌'} {name.ljust(w)} {detail if not ok else ''}")
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} cek lolos")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
