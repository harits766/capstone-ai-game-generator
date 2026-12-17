"""Test bagian ML: ranker membaca artefak, kontrak GameRanker, dan skor acara."""
from __future__ import annotations

import pytest

from core import config
from core.adapters import GameRanker, build_services
from core.contracts import EventProfile
from models import common, scoring
from models.ranker import LibraryRanker, artifacts_ready

pytestmark = pytest.mark.skipif(not artifacts_ready(), reason="jalankan python -m models.train")


@pytest.fixture(scope="module")
def ranker() -> LibraryRanker:
    return LibraryRanker()


def test_ranker_memenuhi_protocol(ranker):
    assert isinstance(ranker, GameRanker)


def test_top_games_lima_game_skor_valid(ranker):
    games = ranker.top_games(None, 10)
    assert len(games) == 5  # 5 game library
    ids = {g.game_id for g in games}
    assert ids == {g["game_id"] for g in common.load_catalog()}
    scores = [g.score for g in games]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert all(g.mechanic in config.ALL_MECHANICS for g in games)
    assert all("bisa-dimainkan" in g.tags for g in games)


def test_top_games_n_dihormati(ranker):
    assert len(ranker.top_games(None, 2)) == 2
    assert ranker.top_games(None, 0) == []


def test_profil_acara_mengubah_skor(ranker):
    kecil = {g.game_id: g.score for g in ranker.top_games(EventProfile(players=3), 5)}
    pas = {g.game_id: g.score for g in ranker.top_games(EventProfile(players=10), 5)}
    # Undercover & Tabu Kilat minimal 4 pemain: skornya turun untuk 3 orang
    assert kecil["undercover"] < pas["undercover"]
    tags = {g.game_id: g.tags for g in ranker.top_games(EventProfile(players=3), 5)}
    assert "jumlah-pemain-tidak-cocok" in tags["undercover"]


def test_model_report_bentuk_halaman_model(ranker):
    report = ranker.model_report()
    models = report["trend_model"]["models"]
    names = {m["model"] for m in models}
    assert {"Baseline naif (= minggu ini)", "Baseline rata-rata 4 minggu"} <= names
    assert len(names) == 7  # 5 model + 2 baseline
    assert all({"MAE", "akurasi_arah"} <= set(m) for m in models)
    assert 0.5 <= report["appeal_model"]["ROC-AUC"] <= 1.0
    assert report["updated"]


def test_score_custom(ranker):
    card = ranker.top_games(None, 1)[0]
    assert 0.0 <= ranker.score_custom(card, players=12, duration_minutes=15) <= 1.0


def test_integrations_menyambung_ranker():
    services = build_services({})
    assert services.has("ranker")
    assert services.ranker.top_games(None, 5)


def test_fit_acara():
    game = {"players_min": 4, "players_max": 20, "players_ideal_min": 6, "players_ideal_max": 14,
            "duration_min": 15, "customizable_from_material": True}
    assert scoring.players_fit(game, 10) == 1.0
    assert scoring.players_fit(game, 18) == 0.6
    assert scoring.players_fit(game, 2) == 0.0
    assert scoring.duration_fit(game, 30) == 1.0
    assert scoring.duration_fit(game, 5) < 1.0
    assert scoring.event_fit(game, "kajian") > scoring.event_fit({}, "kajian")
    fit = scoring.profile_fit(game, 2, 30, "kelas")
    assert scoring.final_score(0.9, fit) < scoring.final_score(0.9, None)
