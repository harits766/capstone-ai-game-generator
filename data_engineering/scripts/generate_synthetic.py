"""Generate the raw synthetic datasets (events, play logs, feedback, weekly trends).

Semua data di sini SIMULASI. Belum ada log pemakaian nyata, jadi kita bikin data
yang meniru log aplikasi party game: perilaku pemain diturunkan dari atribut desain
game di katalog (berapa persen pemain ikut aktif, skor realtime, setup, properti,
kecocokan jumlah pemain, venue, jenis acara) + noise acak.

Output (sengaja "kotor" seperti data lapangan, dibersihin di etl_clean.py):
  data/raw/events_raw.csv
  data/raw/play_logs_raw.csv
  data/raw/feedback_raw.csv
  data/raw/trends_weekly_raw.csv

Jalankan:  python data_engineering/scripts/generate_synthetic.py [--seed 42]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog" / "games_catalog.json"
KEYWORDS = ROOT / "catalog" / "trend_keywords.json"
RAW = ROOT / "data" / "raw"

START = datetime(2026, 1, 5)   # Senin pertama 2026
N_WEEKS = 48                   # s/d akhir November 2026
N_EVENTS = 420
PLAYER_POOL = 2400

EVENT_TYPES = {
    # tipe: (bobot kemunculan, rentang peserta (lognormal mean), peluang outdoor)
    "kajian_halaqah": (0.22, 16, 0.15),
    "organisasi_kampus": (0.20, 24, 0.35),
    "kelas_kampus": (0.14, 30, 0.10),
    "reuni_alumni": (0.14, 20, 0.30),
    "acara_kantor": (0.16, 26, 0.25),
    "arisan_keluarga": (0.14, 14, 0.20),
}

# Asumsi simulasi: seberapa besar tiap atribut desain memengaruhi keseruan (utility laten).
# Didokumentasikan juga di DATA_DICTIONARY.md bagian "Asumsi simulasi".
SIM_WEIGHTS = {
    "participation_expected": 1.20,   # makin banyak yang ikut aktif, makin seru
    "realtime_scoring": 0.45,          # skor/feedback langsung kelihatan
    "team_based": 0.30,                # ada rivalitas kubu
    "customizable_from_material": 0.20,
    "setup_min": -0.025,               # per menit persiapan
    "needs_props": -0.20,
    "duration_over_15": -0.012,        # per menit di atas 15 menit
    "size_outside_ideal": -0.35,
    "size_outside_range": -1.00,
    "outdoor_physical": 0.40,
    "indoor_needs_outdoor": -0.80,
    "reflective_event_depth2": 0.65,   # acara kajian/arisan cocok buat deep talk
    "office_event_depth2": -0.20,
    "late_slot_long_game": -0.08,      # per slot, kalau game > 20 menit
}
GAME_EFFECT_SD = 0.12
PLAY_NOISE_SD = 0.35
RATING_NOISE_SD = 0.80

DEVICE_TYPES = ["android", "ios", "laptop"]
COMMENTS_POS = ["seru banget", "pengen main lagi", "ketawa terus", "bikin akrab", "cepet & rame", "kompak sama kubu",
                "gampang dipahami", "mantap 🔥", "ga kerasa waktunya", "semua ikut main"]
COMMENTS_NEU = ["lumayan", "oke", "biasa aja", "agak lama", "aturannya perlu dijelasin ulang", ""]
COMMENTS_NEG = ["bosen", "kebanyakan nunggu", "ribet persiapannya", "cuma beberapa orang yang main", "kurang cocok sama acaranya",
                "kelamaan", "garing"]


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def utility(g: dict, ev: dict, n_players: int, slot: int, game_eff: float) -> float:
    w = SIM_WEIGHTS
    u = 0.0
    u += w["participation_expected"] * g["participation_expected"]
    u += w["realtime_scoring"] * g["realtime_scoring"]
    u += w["team_based"] * g["team_based"]
    u += w["customizable_from_material"] * g["customizable_from_material"]
    u += w["setup_min"] * g["setup_min"]
    u += w["needs_props"] * (len(g["props"]) > 0)
    u += w["duration_over_15"] * max(0, g["duration_min"] - 15)
    if n_players < g["players_min"] or n_players > g["players_max"]:
        u += w["size_outside_range"]
    elif n_players < g["players_ideal_min"] or n_players > g["players_ideal_max"]:
        u += w["size_outside_ideal"]
    if ev["venue"] == "outdoor" and g["physical_intensity"] == 2:
        u += w["outdoor_physical"]
    if ev["venue"] == "indoor" and not g["indoor_ok"]:
        u += w["indoor_needs_outdoor"]
    if g["conversation_depth"] == 2:
        if ev["event_type"] in ("kajian_halaqah", "arisan_keluarga", "reuni_alumni"):
            u += w["reflective_event_depth2"]
        elif ev["event_type"] == "acara_kantor":
            u += w["office_event_depth2"]
    if g["duration_min"] > 20:
        u += w["late_slot_long_game"] * slot
    return u + game_eff


def make_events(rng: np.random.Generator) -> pd.DataFrame:
    types = list(EVENT_TYPES)
    probs = np.array([EVENT_TYPES[t][0] for t in types]); probs /= probs.sum()
    rows = []
    for i in range(N_EVENTS):
        et = rng.choice(types, p=probs)
        _, mean_n, p_out = EVENT_TYPES[et]
        n = int(np.clip(rng.lognormal(np.log(mean_n), 0.35), 5, 70))
        day = START + timedelta(days=int(rng.integers(0, N_WEEKS * 7)))
        hour = int(rng.choice([8, 9, 10, 13, 15, 16, 19, 20]))
        venue = "outdoor" if rng.random() < p_out else ("mixed" if rng.random() < 0.15 else "indoor")
        rows.append({
            "event_id": f"EV{i + 1:04d}",
            "event_date": day.replace(hour=hour, minute=int(rng.choice([0, 15, 30, 45]))),
            "event_type": et,
            "n_participants": n,
            "venue": venue,
            "planned_duration_min": int(rng.choice([60, 90, 120, 150, 180, 210])),
            "host_device": rng.choice(["laptop", "android", "ios"], p=[0.7, 0.2, 0.1]),
            "city": rng.choice(["Jakarta", "Bandung", "Depok", "Bogor", "Yogyakarta", "Surabaya", "Malang", "Semarang"]),
        })
    df = pd.DataFrame(rows).sort_values("event_date").reset_index(drop=True)
    df["event_id"] = [f"EV{i + 1:04d}" for i in range(len(df))]
    return df


def make_plays_and_feedback(rng, events: pd.DataFrame, games: list[dict]):
    game_eff = {g["game_id"]: rng.normal(0, GAME_EFFECT_SD) for g in games}
    by_id = {g["game_id"]: g for g in games}
    plays, fb = [], []
    pid = 0
    for ev in events.to_dict("records"):
        n_games = int(rng.integers(3, 7))
        # host pilih game; game yang jumlah pemainnya ga masuk lebih jarang dipilih
        w = np.array([1.0 if g["players_min"] <= ev["n_participants"] <= g["players_max"] else 0.25 for g in games])
        chosen = rng.choice(len(games), size=n_games, replace=False, p=w / w.sum())
        t = ev["event_date"] + timedelta(minutes=int(rng.integers(5, 20)))
        roster = rng.choice(PLAYER_POOL, size=ev["n_participants"], replace=False)
        for slot, gi in enumerate(chosen):
            g = games[gi]
            pid += 1
            attendance = rng.uniform(0.75, 1.0)
            n_players = max(2, int(round(ev["n_participants"] * attendance)))
            u = utility(g, ev, n_players, slot, game_eff[g["game_id"]]) + rng.normal(0, PLAY_NOISE_SD)
            active_ratio = float(np.clip(g["participation_expected"] * rng.uniform(0.82, 1.0) + 0.05 * np.tanh(u - 1.5), 0.05, 1.0))
            n_active = max(1, int(round(n_players * active_ratio)))
            completed = rng.random() < sigmoid(2.0 + 0.9 * (u - 1.4))
            planned_s = g["duration_min"] * 60
            dur_s = planned_s * (rng.uniform(0.85, 1.25) if completed else rng.uniform(0.25, 0.7))
            replay = completed and rng.random() < sigmoid(-1.2 + 1.1 * (u - 1.4))
            rounds = max(1, int(round((dur_s / planned_s) * rng.integers(3, 8))))
            setup_s = g["setup_min"] * 60 * rng.uniform(0.6, 1.6)
            play_id = f"PL{pid:05d}"
            plays.append({
                "play_id": play_id, "event_id": ev["event_id"], "game_name": g["name"], "slot_order": slot + 1,
                "started_at": t, "setup_seconds": round(setup_s, 1), "duration_seconds": round(dur_s, 1),
                "n_players": n_players, "n_active_players": n_active, "rounds_played": rounds,
                "completed": completed, "replay_requested": replay,
                "skipped_by_host": (not completed) and rng.random() < 0.4,
            })
            t = t + timedelta(seconds=setup_s + dur_s + rng.integers(60, 420))
            # feedback dari sebagian pemain aktif
            resp_rate = rng.uniform(0.35, 0.85)
            responders = rng.choice(roster, size=min(len(roster), max(1, int(round(n_active * resp_rate)))), replace=False)
            for p in responders:
                lat = u + rng.normal(0, RATING_NOISE_SD)
                rating = int(np.clip(np.round(3.45 + 0.55 * (lat - 1.4)), 1, 5))
                fun = int(np.clip(np.round(rating + rng.normal(0, 0.6)), 1, 5))
                would = bool(rng.random() < sigmoid(-0.1 + 0.9 * (lat - 1.4)))
                pool = COMMENTS_POS if rating >= 4 else COMMENTS_NEU if rating == 3 else COMMENTS_NEG
                fb.append({
                    "feedback_id": None, "play_id": play_id, "player_id": f"U{int(p):05d}",
                    "submitted_at": t + timedelta(seconds=int(rng.integers(5, 600))),
                    "rating": rating, "fun_score": fun, "would_play_again": would,
                    "comment": rng.choice(pool) if rng.random() < 0.55 else "",
                    "device": rng.choice(DEVICE_TYPES, p=[0.72, 0.25, 0.03]),
                })
    plays = pd.DataFrame(plays)
    fb = pd.DataFrame(fb)
    fb["feedback_id"] = [f"FB{i + 1:06d}" for i in range(len(fb))]
    return plays, fb


def make_trends(rng, keywords: dict) -> pd.DataFrame:
    rows = []
    for kw in keywords["keywords"]:
        base, slope = kw["base_interest"], kw["weekly_slope"]
        phase = rng.uniform(0, 2 * np.pi)
        for wk in range(N_WEEKS):
            season = 6 * np.sin(2 * np.pi * wk / 26 + phase)
            holiday = 8 if 9 <= wk <= 12 else 0   # Ramadan/Lebaran 2026 (Mar) lagi rame acara kumpul
            v = base + slope * wk + season + holiday + rng.normal(0, 4)
            rows.append({"week_start": (START + timedelta(weeks=wk)).date(), "keyword": kw["keyword"],
                         "region": "ID", "interest": int(np.clip(round(v), 0, 100))})
    df = pd.DataFrame(rows)
    df["interest"] = (df["interest"] * 100 / df.groupby("keyword")["interest"].transform("max")).round().astype(int)
    return df


# ---------------- data kotor (biar ETL ada kerjaannya) ----------------
def dirty_name(rng, name: str) -> str:
    r = rng.random()
    if r < 0.12: return name.lower()
    if r < 0.18: return name.upper()
    if r < 0.26: return f"  {name} "
    if r < 0.31: return name.replace(" ", "-").replace("...", "")
    if r < 0.35: return name.replace(" ", "")
    return name


def fmt_ts(rng, ts: datetime) -> str:
    r = rng.random()
    if r < 0.70: return ts.strftime("%Y-%m-%dT%H:%M:%S")
    if r < 0.90: return ts.strftime("%d/%m/%Y %H:%M")
    return str(int(ts.timestamp()))  # epoch detik (dari client lama)


def make_dirty(rng, events, plays, fb, trends):
    plays = plays.copy(); fb = fb.copy(); events = events.copy(); trends = trends.copy()
    plays["game_name"] = [dirty_name(rng, n) for n in plays["game_name"]]
    plays["started_at"] = [fmt_ts(rng, t) for t in plays["started_at"]]
    fb["submitted_at"] = [fmt_ts(rng, t) for t in fb["submitted_at"]]
    events["event_date"] = events["event_date"].dt.strftime("%Y-%m-%d %H:%M")
    # outlier durasi (timer ga ke-stop / jam HP ngaco)
    idx = rng.choice(len(plays), size=int(len(plays) * 0.012), replace=False)
    plays.loc[idx, "duration_seconds"] = rng.choice([-30.0, 0.0, 86400.0, 99999.0], size=len(idx))
    # n_active > n_players (double count reconnect)
    idx = rng.choice(len(plays), size=int(len(plays) * 0.01), replace=False)
    plays.loc[idx, "n_active_players"] = plays.loc[idx, "n_players"] + rng.integers(1, 4, size=len(idx))
    # bool tersimpan sebagai string campur
    for col in ("completed", "replay_requested", "skipped_by_host"):
        plays[col] = [rng.choice(["true", "1", "True"]) if v else rng.choice(["false", "0", "False"]) for v in plays[col]]
    # rating hilang / di luar skala
    m = rng.random(len(fb))
    fb["rating"] = fb["rating"].astype("object")
    fb.loc[m < 0.03, "rating"] = None
    fb.loc[(m >= 0.03) & (m < 0.04), "rating"] = rng.choice([0, 6, 10], size=int(((m >= 0.03) & (m < 0.04)).sum()))
    fb.loc[(m >= 0.04) & (m < 0.045), "fun_score"] = None
    fb["would_play_again"] = [rng.choice(["ya", "yes", "1", "true"]) if v else rng.choice(["tidak", "no", "0", "false"]) for v in fb["would_play_again"]]
    # duplikat kiriman (double tap submit)
    dup_p = plays.sample(frac=0.01, random_state=int(rng.integers(1e9)))
    plays = pd.concat([plays, dup_p]).sample(frac=1.0, random_state=1).reset_index(drop=True)
    dup_f = fb.sample(frac=0.02, random_state=int(rng.integers(1e9)))
    fb = pd.concat([fb, dup_f]).sample(frac=1.0, random_state=2).reset_index(drop=True)
    # feedback yatim (play_id ga ada)
    orphan = fb.sample(n=25, random_state=3).copy(); orphan["play_id"] = "PL99999"; orphan["feedback_id"] = [f"FBX{i:04d}" for i in range(25)]
    fb = pd.concat([fb, orphan]).reset_index(drop=True)
    # tren: beberapa minggu kosong
    trends["interest"] = trends["interest"].astype("object")
    trends.loc[trends.sample(frac=0.02, random_state=4).index, "interest"] = None
    return events, plays, fb, trends


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    games = json.loads(CATALOG.read_text(encoding="utf-8"))["games"]
    keywords = json.loads(KEYWORDS.read_text(encoding="utf-8"))

    events = make_events(rng)
    plays, fb = make_plays_and_feedback(rng, events, games)
    trends = make_trends(rng, keywords)
    events, plays, fb, trends = make_dirty(rng, events, plays, fb, trends)

    RAW.mkdir(parents=True, exist_ok=True)
    events.to_csv(RAW / "events_raw.csv", index=False)
    plays.to_csv(RAW / "play_logs_raw.csv", index=False)
    fb.to_csv(RAW / "feedback_raw.csv", index=False)
    trends.to_csv(RAW / "trends_weekly_raw.csv", index=False)
    print(f"raw: events={len(events)} plays={len(plays)} feedback={len(fb)} trends={len(trends)}")


if __name__ == "__main__":
    main()
