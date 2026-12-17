"""LibraryRanker: implementasi core.adapters.GameRanker milik ML Engineer.

Membaca artefak hasil `python -m models.train` (tidak melatih saat app jalan):
- library_scores.csv  -> skor dasar tren + daya tarik 5 game library
- model_report.json   -> metrik untuk halaman Model
- appeal_model.joblib -> skor daya tarik game custom (dimuat hanya bila dipakai)

Disambungkan lewat integrations.py: build_overrides()['ranker'].
Tidak boleh import streamlit.
"""
from __future__ import annotations

import csv
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from core import config
from core.contracts import EventProfile, GameCard
from models import common, feedback, scoring

log = logging.getLogger(__name__)


class ArtifactsMissing(RuntimeError):
    """Artefak model belum dibuat. Jalankan `python -m models.train`."""


def artifacts_ready(directory: Path | None = None) -> bool:
    d = directory or common.ARTIFACTS_DIR
    return (d / common.LIBRARY_SCORES.name).exists() and (d / common.MODEL_REPORT.name).exists()


def _playable_mechanic(game_id: str) -> str | None:
    """Mekanik engine resmi dari App Developer (engine.library.PLAYABLE_MECHANIC)."""
    try:
        from engine.library import PLAYABLE_MECHANIC
    except Exception:  # engine tidak ada: anggap belum ada yang bisa dimainkan
        return None
    return PLAYABLE_MECHANIC.get(game_id)


class LibraryRanker:
    """Ranking 5 game library, disesuaikan dengan profil acara host."""

    def __init__(self, artifacts_dir: Path | None = None, catalog: list[dict] | None = None):
        self.dir = artifacts_dir or common.ARTIFACTS_DIR
        if not artifacts_ready(self.dir):
            raise ArtifactsMissing(
                f"Artefak model belum ada di {self.dir}. Jalankan `python -m models.train`.")
        self._catalog = {g["game_id"]: g for g in (catalog or common.load_catalog())}
        self._scores = self._read_scores()
        # Callable -> DataFrame feedback pengguna (core.feedback.FeedbackStore.frame), disambung app.
        self.feedback_source = None
        self._report = json.loads((self.dir / common.MODEL_REPORT.name)
                                  .read_text(encoding="utf-8"))
        fb_path = self.dir / common.FEEDBACK_MODEL.name
        # Model feedback hasil retrain (models.feedback.train); kosong bila belum pernah dilatih.
        self.feedback_model: dict[str, Any] = (json.loads(fb_path.read_text(encoding="utf-8"))
                                               if fb_path.exists() else {})

    # ------------------------------------------------------------ GameRanker
    def top_games(self, profile: EventProfile | None = None, n: int = 10) -> list[GameCard]:
        ranked = self.rank(profile)
        return [item["card"] for item in ranked[: max(0, n)]]

    def model_report(self) -> dict[str, Any]:
        return self._report

    # ------------------------------------------------------------ tambahan
    def rank(self, profile: EventProfile | None = None) -> list[dict[str, Any]]:
        """Ranking lengkap dengan rincian skor (dipakai tool agent untuk menjelaskan)."""
        items = []
        for row in self._scores:
            game = self._catalog.get(row["game_id"])
            if game is None:
                continue
            model_base = float(row["base_score"])
            fb = self._feedback_summary().get(row["game_id"])
            base = feedback.blend(model_base, fb)
            fit = None
            if profile is not None:
                fit = scoring.profile_fit(game, profile.players, profile.duration_minutes,
                                          profile.event_type, profile.topic)
            score = scoring.final_score(base, fit)
            items.append({
                "game_id": row["game_id"],
                "title": game["name"],
                "score": score,
                "base_score": base,
                "model_score": model_base,
                "feedback": fb,
                "trend_score": float(row["trend_score"]),
                "appeal_score": float(row["appeal_score"]),
                "trend_delta": float(row["trend_delta"]),
                "fit": fit,
                "playable": _playable_mechanic(row["game_id"]) is not None,
                "card": self._card(game, score, float(row["trend_delta"]), fit),
            })
        items.sort(key=lambda it: it["score"], reverse=True)
        for i, it in enumerate(items, 1):
            it["rank"] = i
        return items

    def score_custom(self, card: GameCard, base_game_id: str = "",
                     players: int | None = None, duration_minutes: int | None = None) -> float:
        """Skor daya tarik (0..1) game custom lewat model BGG. 0,0 bila model tidak bisa dimuat."""
        try:
            from models import appeal

            bundle = _load_appeal(str(self.dir / common.APPEAL_MODEL.name))
            base = base_game_id or self._nearest_base(card.mechanic)
            row = appeal.custom_profile(base, players, duration_minutes)
            return round(float(appeal.predict_proba(bundle, row)[0]), 4)
        except Exception:
            log.exception("skor daya tarik game custom gagal")
            return 0.0

    def _feedback_summary(self) -> dict[str, dict]:
        """Ringkasan feedback pengguna (models.feedback). Kosong bila sumber belum disambung."""
        trained = self.feedback_model.get("per_game") or {}
        prior = self.feedback_model.get("prior")
        if self.feedback_source is None:
            return trained
        try:
            live = feedback.per_game(self.feedback_source(), prior=prior)
        except Exception:
            log.exception("feedback live tidak bisa dibaca, pakai model feedback hasil retrain")
            return trained
        return live or trained

    @property
    def data_week(self) -> str:
        return self._scores[0]["week_start"] if self._scores else ""

    # ------------------------------------------------------------ internal
    def _read_scores(self) -> list[dict[str, str]]:
        with (self.dir / common.LIBRARY_SCORES.name).open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))

    def _nearest_base(self, mechanic: str) -> str:
        for game_id, mech in scoring.NEAREST_MECHANIC.items():
            if mech == mechanic:
                return game_id
        return "kuis_kilat"

    def _card(self, game: dict, score: float, trend_delta: float,
              fit: dict[str, float] | None) -> GameCard:
        playable = _playable_mechanic(game["game_id"])
        mechanic = playable or scoring.NEAREST_MECHANIC.get(game["game_id"], "quiz")
        tags = ["library", "bisa-dimainkan" if playable else "belum-ada-mekanik-engine"]
        if fit is not None and fit["pemain"] == 0.0:
            tags.append("jumlah-pemain-tidak-cocok")
        return GameCard(
            game_id=game["game_id"],
            title=game["name"],
            mechanic=mechanic,
            description=game.get("description", ""),
            rules=tuple(game.get("how_to_play", ())),
            roles=config.CUSTOM_GAME_REQUIRED_ROLES,
            score=score,
            trend_delta=round(trend_delta, 4),
            is_custom=False,
            tags=tuple(tags),
        )


@lru_cache(maxsize=2)
def _load_appeal(path: str) -> dict:
    import joblib

    return joblib.load(path)
