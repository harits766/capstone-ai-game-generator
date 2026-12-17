import pytest

from core import config
from core.contracts import GameCard, Question, RoomSpec, ValidationError, validate_custom_game
from tests.conftest import QUESTIONS, make_game


def test_batas_sistem_sesuai_dokumen():
    assert (config.MIN_PLAYERS, config.MAX_PLAYERS) == (2, 30)
    assert (config.MIN_ROUNDS, config.MAX_ROUNDS) == (3, 15)
    assert (config.MIN_SECONDS_PER_ROUND, config.MAX_SECONDS_PER_ROUND) == (10, 120)
    assert config.MAX_SESSION_SECONDS == 3600
    assert config.MAX_DOCUMENT_BYTES == 5 * 1024 * 1024
    assert config.MAX_DOCUMENT_CHARS == 20_000
    assert config.QUESTION_CACHE_TTL_SECONDS == 1800
    assert config.ROOM_IDLE_TTL_SECONDS == 7200
    assert config.MAX_ACTIVE_ROOMS == 20
    assert config.MECHANICS == ("quiz", "survival", "kubu")
    assert len(config.LIBRARY_MECHANICS) == 5


def test_sesi_terpanjang_masih_di_bawah_60_menit():
    total = config.estimate_session_seconds(config.MAX_ROUNDS, config.MAX_SECONDS_PER_ROUND)
    assert total <= config.MAX_SESSION_SECONDS


def test_rounds_for_duration_dijepit():
    assert config.rounds_for_duration(3, 120) == config.MIN_ROUNDS
    assert config.rounds_for_duration(600, 10) == config.MAX_ROUNDS
    assert config.MIN_ROUNDS <= config.rounds_for_duration(15, 20) <= config.MAX_ROUNDS


def test_question_validasi():
    with pytest.raises(ValidationError):
        Question("", ("a", "b"), 0)
    with pytest.raises(ValidationError):
        Question("x", ("a",), 0)
    with pytest.raises(ValidationError):
        Question("x", ("a", "a"), 0)
    with pytest.raises(ValidationError):
        Question("x", ("a", "b"), 2)


def test_custom_game_aturan_kunci():
    ok = GameCard("c1", "Custom", "quiz", "desc", ("r1", "r2", "r3", "r4"),
                  roles=("host", "peserta"))
    assert validate_custom_game(ok) == []
    kurang = GameCard("c2", "Custom", "quiz", "desc", ("r1", "r2", "r3"),
                      roles=("host", "peserta"))
    assert validate_custom_game(kurang)
    kebanyakan = GameCard("c3", "Custom", "quiz", "desc", tuple(f"r{i}" for i in range(8)),
                          roles=("host", "peserta"))
    assert validate_custom_game(kebanyakan)
    tanpa_peserta = GameCard("c4", "Custom", "quiz", "desc", ("r1", "r2", "r3", "r4"),
                             roles=("host",))
    assert any("peserta" in p for p in validate_custom_game(tanpa_peserta))
    with pytest.raises(ValidationError):
        GameCard("c5", "Custom", "bukan-mekanik", "desc", ("r1", "r2", "r3", "r4"))


def test_room_spec_menolak_di_luar_batas():
    with pytest.raises(ValidationError):
        RoomSpec(make_game(), QUESTIONS[:2], 20).validate()
    with pytest.raises(ValidationError):
        RoomSpec(make_game(), QUESTIONS[:3], 5).validate()
    with pytest.raises(ValidationError):
        RoomSpec(make_game(), QUESTIONS[:3], 20, max_players=31).validate()
    with pytest.raises(ValidationError):
        RoomSpec(make_game(), QUESTIONS[:16], 20).validate()
    RoomSpec(make_game(), QUESTIONS[:15], 120).validate()  # 15 ronde x 120 dtk + overhead <= 60 menit
