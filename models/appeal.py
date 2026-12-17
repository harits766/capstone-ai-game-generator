"""Model daya tarik (cold start) dari data BoardGameGeek.

Masalah cold start: game kita (dan game custom buatan host) belum punya riwayat
minat. Jadi model belajar dari ±4.300 game party BGG: dari profil game (jumlah
pemain, durasi, umur minimal, kategori, mekanik) tebak apakah game itu
"disukai" (rating rata-rata `average` >= median data latih).

Input : data_engineering/data/features/bgg_appeal.csv
Skor  : data_engineering/data/features/game_profiles.csv (5 game library, kolom
        fitur sama persis). Game custom memakai profil game library terdekat
        lalu jumlah pemain dan durasinya ditimpa.
Evaluasi: holdout 20% (test) + 5-fold CV di 80% sisanya, metrik ROC-AUC.
Tidak boleh import streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from models import common

TARGET_SOURCE = "average"
BASELINE = "Baseline (tebak kelas terbanyak)"


def feature_cols() -> list[str]:
    spec = common.feature_spec()["bgg_appeal.csv"]
    bad = set(spec.get("do_not_use_as_feature", [])) | set(spec.get("target", []))
    bad |= {"users_rated", "log_users_rated", "average", "bayes_average"}
    return [c for c in spec["numeric"] if c not in bad]


def load_bgg(path=None) -> pd.DataFrame:
    d = pd.read_csv(path or common.BGG_APPEAL)
    return d[d["bayes_average"] > 0].reset_index(drop=True)


def load_profiles(path=None) -> pd.DataFrame:
    return pd.read_csv(path or common.GAME_PROFILES)


def candidates() -> dict:
    from sklearn.dummy import DummyClassifier
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    s = common.SEED
    return {
        BASELINE: DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": make_pipeline(StandardScaler(),
                                             LogisticRegression(max_iter=2000)),
        "Random Forest": RandomForestClassifier(n_estimators=400, min_samples_leaf=5,
                                                max_features=0.4, random_state=s, n_jobs=-1),
        "Gradient Boosting (HistGB)": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.05, min_samples_leaf=20, l2_regularization=1.0,
            random_state=s),
        "MLP (Neural Net)": make_pipeline(StandardScaler(), MLPClassifier(
            hidden_layer_sizes=(64, 32), alpha=1e-2, max_iter=1500, early_stopping=True,
            random_state=s)),
    }


@dataclass
class AppealResult:
    rows: list[dict]
    best: str
    model: object
    threshold: float
    n_games: int
    library_scores: dict[str, float]


def train(df: pd.DataFrame | None = None, profiles: pd.DataFrame | None = None) -> AppealResult:
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

    df = load_bgg() if df is None else df
    profiles = load_profiles() if profiles is None else profiles
    feats = feature_cols()
    Xtr, Xte, rtr, rte = train_test_split(df[feats].fillna(0), df[TARGET_SOURCE],
                                          test_size=0.2, random_state=common.SEED)
    threshold = float(rtr.median())  # median dari data LATIH saja, anti-bocor
    ytr, yte = (rtr >= threshold).astype(int), (rte >= threshold).astype(int)
    cv = StratifiedKFold(5, shuffle=True, random_state=common.SEED)
    rows = []
    for name, model in candidates().items():
        cv_auc = cross_val_score(model, Xtr, ytr, cv=cv, scoring="roc_auc")
        model.fit(Xtr, ytr)
        proba = model.predict_proba(Xte)[:, 1]
        rows.append({
            "model": name,
            "ROC-AUC": round(float(roc_auc_score(yte, proba)), 3),
            "akurasi": round(float(accuracy_score(yte, proba >= 0.5)), 3),
            "cv_ROC-AUC": round(float(np.mean(cv_auc)), 3),
        })
    res = pd.DataFrame(rows)
    best = str(res[res["model"] != BASELINE].sort_values("cv_ROC-AUC", ascending=False)
               .iloc[0]["model"])
    for r in rows:
        r["dipakai"] = r["model"] == best
    final = candidates()[best]
    final.fit(df[feats].fillna(0), (df[TARGET_SOURCE] >= threshold).astype(int))
    lib = final.predict_proba(profiles[feats].fillna(0))[:, 1]
    return AppealResult(rows=rows, best=best, model=final, threshold=threshold,
                        n_games=len(df),
                        library_scores={g: round(float(p), 4)
                                        for g, p in zip(profiles["game_id"], lib)})


def custom_profile(base_game_id: str, max_players: int | None = None,
                   duration_minutes: int | None = None,
                   profiles: pd.DataFrame | None = None) -> pd.DataFrame:
    """Profil BGG game custom = profil game library dasar, pemain & durasi ditimpa."""
    prof = (load_profiles() if profiles is None else profiles).set_index("game_id")
    base = base_game_id if base_game_id in prof.index else prof.index[0]
    row = prof.loc[[base]].copy()
    if max_players:
        row["maxplayers"] = int(max_players)
    if duration_minutes:
        row["playingtime"] = int(duration_minutes)
    return row.reset_index()


def predict_proba(bundle: dict, rows: pd.DataFrame) -> np.ndarray:
    return bundle["model"].predict_proba(rows[bundle["features"]].fillna(0))[:, 1]
