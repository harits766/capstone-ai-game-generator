"""Bangun tabel fitur siap-ML dari data/clean -> data/features

  game_features.csv  : 1 baris per game (atribut katalog + agregat perilaku + fitur tren + target engagement_score)
  play_features.csv  : 1 baris per sesi main (konteks acara + atribut game + tren minggu sebelumnya + target per sesi + split waktu)
  feature_spec.json  : daftar kolom per peran (id / fitur numerik / fitur kategorikal / target / jangan-dipakai)

Jalankan:  python data_engineering/scripts/build_features.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
FEAT = ROOT / "data" / "features"

PRIOR_M = 30            # bobot prior buat rating Bayesian (shrinkage ke rata-rata global)
SPLIT_VALID = "2026-09-01"
SPLIT_TEST = "2026-11-01"
ENGAGEMENT_WEIGHTS = {   # komponen target engagement_score (masing-masing dinormalisasi 0-1 antar game)
    "rating_bayes": 0.35,
    "would_play_again_rate": 0.20,
    "completion_rate": 0.15,
    "replay_rate": 0.15,
    "avg_active_ratio": 0.15,
}
CATALOG_NUM = ["players_min", "players_max", "players_ideal_min", "players_ideal_max", "duration_min", "setup_min",
               "n_props", "participation_expected", "physical_intensity", "conversation_depth"]
CATALOG_BOOL = ["needs_phone", "realtime_scoring", "team_based", "customizable_from_material", "ai_assisted",
                "indoor_ok", "outdoor_ok"]
CATALOG_CAT = ["category", "mechanic_primary", "content_source"]


def trend_by_mechanic(trends: pd.DataFrame) -> pd.DataFrame:
    t = trends.groupby(["mechanic", "week_start"], as_index=False)["interest"].mean()
    t["week_start"] = pd.to_datetime(t["week_start"])
    return t.sort_values(["mechanic", "week_start"])


def trend_summary(tm: pd.DataFrame) -> pd.DataFrame:
    last = tm["week_start"].max()
    rows = []
    for mech, g in tm.groupby("mechanic"):
        g = g.set_index("week_start")["interest"]
        last4 = g[g.index > last - pd.Timedelta(weeks=4)].mean()
        prev8 = g[(g.index <= last - pd.Timedelta(weeks=4)) & (g.index > last - pd.Timedelta(weeks=12))].mean()
        w12 = g[g.index > last - pd.Timedelta(weeks=12)]
        slope = np.polyfit(np.arange(len(w12)), w12.values, 1)[0] if len(w12) > 2 else 0.0
        w52 = g.values
        slope_all = np.polyfit(np.arange(len(w52)), w52, 1)[0]
        rows.append({"mechanic": mech, "trend_level_last4w": round(last4, 2), "trend_momentum": round(last4 / prev8, 3),
                     "trend_slope_12w": round(slope, 3), "trend_slope_all": round(slope_all, 3)})
    return pd.DataFrame(rows)


def minmax(s: pd.Series) -> pd.Series:
    return (s - s.min()) / (s.max() - s.min()) if s.max() > s.min() else s * 0


def build_game_features(games, plays, fb, tsum) -> pd.DataFrame:
    p = plays.groupby("game_id").agg(
        n_plays=("play_id", "count"), n_events=("event_id", "nunique"),
        completion_rate=("completed", "mean"), replay_rate=("replay_requested", "mean"), skip_rate=("skipped_by_host", "mean"),
        avg_active_ratio=("active_ratio", "mean"), median_duration_min=("duration_seconds", lambda s: s.median() / 60),
        avg_setup_min=("setup_seconds", lambda s: s.mean() / 60), avg_players=("n_players", "mean"))
    f = fb.merge(plays[["play_id", "game_id"]], on="play_id")
    glob = f["rating"].mean()
    q = f.groupby("game_id").agg(n_ratings=("rating", "count"), rating_mean=("rating", "mean"), rating_std=("rating", "std"),
                                 pct_rating_4plus=("rating", lambda s: (s >= 4).mean()), fun_mean=("fun_score", "mean"),
                                 would_play_again_rate=("would_play_again", "mean"), comment_rate=("comment", lambda s: (s != "").mean()))
    q["rating_bayes"] = (q["n_ratings"] * q["rating_mean"] + PRIOR_M * glob) / (q["n_ratings"] + PRIOR_M)
    df = games[["game_id", "name"] + CATALOG_CAT + CATALOG_NUM + CATALOG_BOOL].merge(p, on="game_id", how="left").merge(q, on="game_id", how="left")
    df = df.merge(tsum.rename(columns={"mechanic": "mechanic_primary"}), on="mechanic_primary", how="left")
    df["engagement_score"] = sum(w * minmax(df[c].astype(float)) for c, w in ENGAGEMENT_WEIGHTS.items()).round(4)
    for c in df.select_dtypes("float").columns:
        df[c] = df[c].round(4)
    return df


def build_play_features(games, events, plays, fb, tm) -> pd.DataFrame:
    g = games[["game_id"] + CATALOG_CAT + CATALOG_NUM + CATALOG_BOOL]
    f = fb.groupby("play_id").agg(n_feedback=("feedback_id", "count"), avg_rating=("rating", "mean"),
                                  avg_fun=("fun_score", "mean"), would_play_again_rate=("would_play_again", "mean"))
    df = plays.merge(events[["event_id", "event_date", "event_type", "n_participants", "venue", "planned_duration_min", "city"]], on="event_id")
    df = df.merge(g, on="game_id").merge(f, on="play_id", how="left")
    df["event_date"] = pd.to_datetime(df["event_date"])
    df["month"] = df["event_date"].dt.month
    df["weekday"] = df["event_date"].dt.weekday
    df["hour"] = df["event_date"].dt.hour
    df["size_in_ideal"] = df["n_players"].between(df["players_ideal_min"], df["players_ideal_max"])
    df["size_in_range"] = df["n_players"].between(df["players_min"], df["players_max"])
    df["venue_fit"] = ~((df["venue"] == "indoor") & ~df["indoor_ok"]) & ~((df["venue"] == "outdoor") & ~df["outdoor_ok"])
    # tren mekanik di minggu SEBELUM acara (biar ga bocor info masa depan)
    df["week_start"] = df["event_date"].dt.to_period("W-SUN").dt.start_time - pd.Timedelta(weeks=1)
    tm2 = tm.rename(columns={"mechanic": "mechanic_primary", "interest": "trend_interest_prev_week"})
    df = df.merge(tm2, on=["mechanic_primary", "week_start"], how="left")
    df["trend_interest_prev_week"] = df["trend_interest_prev_week"].fillna(df.groupby("mechanic_primary")["trend_interest_prev_week"].transform("mean"))
    df["split"] = np.where(df["event_date"] < SPLIT_VALID, "train", np.where(df["event_date"] < SPLIT_TEST, "valid", "test"))
    for c in ("completed", "replay_requested", "skipped_by_host"):
        df[c] = df[c].astype(int)
    df = df.drop(columns=["week_start"]).sort_values("started_at").reset_index(drop=True)
    for c in df.select_dtypes("float").columns:
        df[c] = df[c].round(4)
    return df


def main():
    FEAT.mkdir(parents=True, exist_ok=True)
    games = pd.read_csv(CLEAN / "games.csv")
    events = pd.read_csv(CLEAN / "events.csv", parse_dates=["event_date"])
    plays = pd.read_csv(CLEAN / "plays.csv", parse_dates=["started_at"])
    fb = pd.read_csv(CLEAN / "feedback.csv", parse_dates=["submitted_at"])
    trends = pd.read_csv(CLEAN / "trends_weekly.csv")
    tm = trend_by_mechanic(trends)
    gf = build_game_features(games, plays, fb, trend_summary(tm))
    pf = build_play_features(games, events, plays, fb, tm)
    gf.to_csv(FEAT / "game_features.csv", index=False)
    pf.to_csv(FEAT / "play_features.csv", index=False)

    spec = {
        "schema_version": "1.0",
        "game_features.csv": {
            "id": ["game_id", "name"],
            "categorical": CATALOG_CAT,
            "numeric": CATALOG_NUM + CATALOG_BOOL + ["n_plays", "n_events", "completion_rate", "replay_rate", "skip_rate",
                         "avg_active_ratio", "median_duration_min", "avg_setup_min", "avg_players", "n_ratings", "rating_mean",
                         "rating_std", "pct_rating_4plus", "fun_mean", "would_play_again_rate", "comment_rate", "rating_bayes",
                         "trend_level_last4w", "trend_momentum", "trend_slope_12w", "trend_slope_all"],
            "target": ["engagement_score"],
            "engagement_weights": ENGAGEMENT_WEIGHTS,
            "note": "engagement_score dihitung dari kolom perilaku; jangan dipakai bareng komponennya sebagai fitur (leakage).",
        },
        "play_features.csv": {
            "id": ["play_id", "event_id", "game_id"],
            "categorical": ["event_type", "venue", "city"] + CATALOG_CAT,
            "numeric": ["n_participants", "planned_duration_min", "slot_order", "n_players", "month", "weekday", "hour",
                        "size_in_ideal", "size_in_range", "venue_fit", "trend_interest_prev_week"] + CATALOG_NUM + CATALOG_BOOL,
            "target": ["avg_rating", "would_play_again_rate", "completed", "replay_requested", "active_ratio"],
            "post_play_do_not_use_as_feature": ["started_at", "event_date", "setup_seconds", "duration_seconds", "duration_outlier",
                                                "n_active_players", "rounds_played", "skipped_by_host", "n_feedback", "avg_fun"],
            "split_column": "split",
            "split_rule": f"train < {SPLIT_VALID} <= valid < {SPLIT_TEST} <= test (berdasarkan tanggal acara)",
        },
    }
    (FEAT / "feature_spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False))
    print(f"game_features: {gf.shape}  play_features: {pf.shape}  split: {pf['split'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
