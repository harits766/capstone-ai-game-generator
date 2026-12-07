"""ETL: bersihin data mentah -> data/clean/*.csv + reports/etl_report.json

Langkah per tabel:
  games     : flatten katalog JSON -> tabel (list jadi string dipisah '|')
  events    : parse tanggal, validasi kategori
  plays     : normalisasi nama game -> game_id (alias), parse timestamp campur (ISO / dd/mm/yyyy / epoch),
              bool string -> bool, buang duplikat, durasi outlier -> NaN + flag, cap n_active <= n_players
  feedback  : buang duplikat & yatim (play_id ga ada), rating di luar 1..5 -> NaN, bool ya/tidak -> bool
  trends    : map keyword -> mekanik, isi minggu kosong pakai interpolasi linear per keyword

Jalankan:  python data_engineering/scripts/etl_clean.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
REPORTS = ROOT / "reports"
CATALOG = ROOT / "catalog" / "games_catalog.json"
KEYWORDS = ROOT / "catalog" / "trend_keywords.json"

TRUE = {"true", "1", "ya", "yes", "y"}
FALSE = {"false", "0", "tidak", "no", "n"}
report: dict = {}


def to_bool(s: pd.Series) -> pd.Series:
    v = s.astype(str).str.strip().str.lower()
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[v.isin(TRUE)] = True
    out[v.isin(FALSE)] = False
    return out


def parse_ts(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip()
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    iso = s.str.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
    dmy = s.str.match(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")
    epoch = s.str.fullmatch(r"\d{9,11}")
    out[iso] = pd.to_datetime(s[iso].str.replace("T", " "), format="mixed")
    out[dmy] = pd.to_datetime(s[dmy], format="%d/%m/%Y %H:%M")
    out[epoch] = pd.to_datetime(s[epoch].astype("int64"), unit="s")
    return out


def norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def clean_games() -> pd.DataFrame:
    games = json.loads(CATALOG.read_text(encoding="utf-8"))["games"]
    df = pd.DataFrame(games)
    for col in ("mechanics", "how_to_play", "props"):
        df[col] = df[col].apply(lambda xs: "|".join(xs))
    df["default_timers_s"] = df["default_timers_s"].apply(lambda d: json.dumps(d, ensure_ascii=False))
    df["n_props"] = df["props"].apply(lambda s: 0 if s == "" else len(s.split("|")))
    report["games"] = {"rows": len(df)}
    return df


def clean_events() -> pd.DataFrame:
    df = pd.read_csv(RAW / "events_raw.csv")
    n0 = len(df)
    df["event_date"] = pd.to_datetime(df["event_date"], format="%Y-%m-%d %H:%M")
    df = df.drop_duplicates("event_id")
    df = df[df["venue"].isin(["indoor", "outdoor", "mixed"]) & (df["n_participants"] > 0)]
    df["event_week"] = df["event_date"].dt.to_period("W-SUN").dt.start_time.dt.date
    report["events"] = {"raw_rows": n0, "clean_rows": len(df)}
    return df


def clean_plays(games: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    df = pd.read_csv(RAW / "play_logs_raw.csv")
    r = {"raw_rows": len(df)}
    df = df.drop_duplicates()
    r["exact_duplicates_dropped"] = r["raw_rows"] - len(df)
    df = df.drop_duplicates("play_id", keep="first")

    alias = {norm_key(n): gid for n, gid in zip(games["name"], games["game_id"])}
    df["game_id"] = df["game_name"].map(lambda n: alias.get(norm_key(n)))
    r["unmapped_game_names"] = sorted(df.loc[df["game_id"].isna(), "game_name"].unique().tolist())
    r["game_name_variants_fixed"] = int((df["game_name"] != df["game_id"].map(dict(zip(games["game_id"], games["name"])))).sum())
    df = df[df["game_id"].notna()]

    df["started_at"] = parse_ts(df["started_at"])
    r["unparsed_timestamps"] = int(df["started_at"].isna().sum())
    for col in ("completed", "replay_requested", "skipped_by_host"):
        df[col] = to_bool(df[col])

    planned = df["game_id"].map(dict(zip(games["game_id"], games["duration_min"]))) * 60
    bad = (df["duration_seconds"] <= 0) | (df["duration_seconds"] > planned * 3)
    df["duration_outlier"] = bad
    df.loc[bad, "duration_seconds"] = np.nan
    r["duration_outliers_nulled"] = int(bad.sum())

    over = df["n_active_players"] > df["n_players"]
    df.loc[over, "n_active_players"] = df.loc[over, "n_players"]
    r["n_active_capped"] = int(over.sum())
    df["active_ratio"] = (df["n_active_players"] / df["n_players"]).round(4)

    df = df[df["event_id"].isin(events["event_id"])]
    df = df.drop(columns=["game_name"]).sort_values("started_at").reset_index(drop=True)
    r["clean_rows"] = len(df)
    report["plays"] = r
    return df


def clean_feedback(plays: pd.DataFrame) -> pd.DataFrame:
    df = pd.read_csv(RAW / "feedback_raw.csv")
    r = {"raw_rows": len(df)}
    df = df.drop_duplicates(subset=["feedback_id"])
    r["duplicates_dropped"] = r["raw_rows"] - len(df)
    orphan = ~df["play_id"].isin(plays["play_id"])
    r["orphans_dropped"] = int(orphan.sum())
    df = df[~orphan]
    df["submitted_at"] = parse_ts(df["submitted_at"])
    for col in ("rating", "fun_score"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
        bad = ~df[col].between(1, 5)
        r[f"{col}_invalid_or_missing"] = int(bad.sum())
        df.loc[bad, col] = np.nan
        df[col] = df[col].astype("Int64")
    df["would_play_again"] = to_bool(df["would_play_again"])
    df["comment"] = df["comment"].fillna("").astype(str).str.strip()
    df = df.sort_values("submitted_at").reset_index(drop=True)
    r["clean_rows"] = len(df)
    report["feedback"] = r
    return df


def clean_trends() -> pd.DataFrame:
    df = pd.read_csv(RAW / "trends_weekly_raw.csv")
    kw = json.loads(KEYWORDS.read_text(encoding="utf-8"))["keywords"]
    r = {"raw_rows": len(df), "missing_interest": int(df["interest"].isna().sum())}
    df["week_start"] = pd.to_datetime(df["week_start"]).dt.date
    df = df.sort_values(["keyword", "week_start"])
    df["interest_imputed"] = df["interest"].isna()
    df["interest"] = df.groupby("keyword")["interest"].transform(lambda s: s.interpolate(limit_direction="both")).round(1)
    mech = pd.DataFrame([{"keyword": k["keyword"], "mechanic": m} for k in kw for m in k["mechanics"]])
    df = df.merge(mech, on="keyword", how="left")
    r["clean_rows"] = len(df)
    report["trends"] = r
    return df.reset_index(drop=True)


def main():
    CLEAN.mkdir(parents=True, exist_ok=True); REPORTS.mkdir(parents=True, exist_ok=True)
    games = clean_games()
    events = clean_events()
    plays = clean_plays(games, events)
    fb = clean_feedback(plays)
    trends = clean_trends()
    games.to_csv(CLEAN / "games.csv", index=False)
    events.to_csv(CLEAN / "events.csv", index=False)
    plays.to_csv(CLEAN / "plays.csv", index=False)
    fb.to_csv(CLEAN / "feedback.csv", index=False)
    trends.to_csv(CLEAN / "trends_weekly.csv", index=False)
    (REPORTS / "etl_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
