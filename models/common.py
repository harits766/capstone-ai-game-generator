"""Path data dan artefak model. Satu tempat supaya train dan ranker sepakat."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEATURES_DIR = ROOT / "data_engineering" / "data" / "features"
CATALOG_PATH = ROOT / "data_engineering" / "catalog" / "games_catalog.json"
TREND_PANEL = FEATURES_DIR / "trend_panel.csv"
BGG_APPEAL = FEATURES_DIR / "bgg_appeal.csv"
GAME_PROFILES = FEATURES_DIR / "game_profiles.csv"
FEATURE_SPEC = FEATURES_DIR / "feature_spec.json"

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
TREND_MODEL = ARTIFACTS_DIR / "trend_model.joblib"
APPEAL_MODEL = ARTIFACTS_DIR / "appeal_model.joblib"
LIBRARY_SCORES = ARTIFACTS_DIR / "library_scores.csv"
MODEL_REPORT = ARTIFACTS_DIR / "model_report.json"
FEEDBACK_MODEL = ARTIFACTS_DIR / "feedback_model.json"

SEED = 42


def feature_spec() -> dict:
    """Kontrak kolom dari Data Engineer (feature_spec.json v2.0)."""
    return json.loads(FEATURE_SPEC.read_text(encoding="utf-8"))


def load_catalog() -> list[dict]:
    """Katalog 5 game library (games_catalog.json) dalam bentuk dict mentah."""
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["games"]
    except (OSError, ValueError, KeyError):
        return []
