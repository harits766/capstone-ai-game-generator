"""Tes katalog library (games_catalog.json) dan soal dummy."""
from __future__ import annotations

from core import config
from engine import library
from ui import specs


def test_katalog_punya_5_game_asli():
    games = library.load_library()
    assert [g.game_id for g in games] == [
        "kuis_kilat", "tabu_kilat", "satu_frekuensi", "undercover", "gelombang_pikiran"]


def test_semua_game_library_playable_dan_memakai_timer_katalog():
    games = {g.game_id: g for g in library.load_library()}
    assert all(g.playable for g in games.values())
    assert games["kuis_kilat"].default_seconds == 15
    card = games["kuis_kilat"].to_card()
    assert card.mechanic == "kuis" and card.mechanic in config.LIBRARY_MECHANICS
    assert not games["kuis_kilat"].uses_content_bank
    for gid in ("tabu_kilat", "satu_frekuensi", "undercover", "gelombang_pikiran"):
        card = games[gid].to_card()
        assert card.mechanic in config.LIBRARY_MECHANICS
        assert games[gid].uses_content_bank


def test_batas_katalog_dijepit_ke_aturan_kunci():
    for g in library.load_library():
        assert config.MIN_SECONDS_PER_ROUND <= g.default_seconds <= config.MAX_SECONDS_PER_ROUND
        assert config.MIN_PLAYERS <= g.max_players_capped <= config.MAX_PLAYERS


def test_file_katalog_tidak_ada_mengembalikan_kosong(tmp_path):
    assert library.load_library(tmp_path / "tidak_ada.json") == []


def test_soal_dummy_valid_dan_cukup_untuk_room():
    questions, errors = specs.parse_manual_questions(specs.sample_questions_text())
    assert errors == []
    assert len(questions) >= config.MIN_ROUNDS
