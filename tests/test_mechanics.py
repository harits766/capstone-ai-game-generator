"""Uji 5 mekanik: prepare_round / submit / score / eliminate."""
import pytest

from core import config
from core.contracts import ValidationError
from engine.mechanics import build_mechanic
from engine.room import Phase
from tests.conftest import make_spec


def _start(store, clock, mechanic="quiz", rounds=3, n_players=4, seconds=20):
    room = store.create_room(make_spec(mechanic, rounds, seconds), now=clock())
    ids = []
    for i in range(n_players):
        _, pid = store.join(room.code, f"P{i}", now=clock())
        ids.append(pid)
    store.start(room.code, room.host_token, now=clock())
    return room, ids


def _to_answer(store, clock, code, token):
    """Brief -> question -> answer memakai tombol host."""
    view = store.advance(code, token, now=clock())
    assert view.phase is Phase.QUESTION
    view = store.advance(code, token, now=clock())
    assert view.phase is Phase.ANSWER
    return view


def _answer(store, clock, code, pid, question, correct=True):
    idx = question.answer_index if correct else (question.answer_index + 1) % len(question.options)
    return store.submit(code, pid, idx, now=clock())


def test_quiz_100_poin(store, clock):
    room, ids = _start(store, clock)
    view = _to_answer(store, clock, room.code, room.host_token)
    q = view.question
    for pid in ids:
        _answer(store, clock, room.code, pid, q, correct=(pid == ids[0]))
    view = store.view(room.code, now=clock())
    assert view.phase is Phase.REVEAL
    scores = {p.id: p.score for p in view.players}
    assert scores[ids[0]] == config.POINTS_CORRECT
    assert all(scores[p] == 0 for p in ids[1:])
    assert sum(view.counts) == len(ids)


def test_survival_eliminasi_dan_menang_terakhir(store, clock):
    room, ids = _start(store, clock, mechanic="survival", rounds=5, n_players=3)
    view = _to_answer(store, clock, room.code, room.host_token)
    q = view.question
    for pid in ids:
        _answer(store, clock, room.code, pid, q, correct=(pid == ids[0]))
    view = store.view(room.code, now=clock())
    assert len(view.last_result.eliminated) == 2
    assert view.alive_count == 1
    # satu peserta tersisa -> game selesai lebih awal
    store.advance(room.code, room.host_token, now=clock())  # reveal -> score
    store.advance(room.code, room.host_token, now=clock())  # score -> final
    assert store.view(room.code, now=clock()).phase is Phase.FINAL


def test_survival_semua_salah_tidak_ada_gugur(store, clock):
    room, ids = _start(store, clock, mechanic="survival", n_players=3)
    view = _to_answer(store, clock, room.code, room.host_token)
    for pid in ids:
        _answer(store, clock, room.code, pid, view.question, correct=False)
    result = store.view(room.code, now=clock()).last_result
    assert result.eliminated == []
    assert "tidak ada yang gugur" in result.note


def test_kubu_membagi_dua_tim_dan_skor_tim(store, clock):
    room, ids = _start(store, clock, mechanic="kubu", n_players=4)
    view = _to_answer(store, clock, room.code, room.host_token)
    teams = {p.id: p.team_name for p in view.players}
    assert set(teams.values()) == {"Kubu Merah", "Kubu Biru"}
    assert abs(sum(1 for t in teams.values() if t == "Kubu Merah") - 2) == 0
    for pid in ids:
        _answer(store, clock, room.code, pid, view.question, correct=True)
    view = store.view(room.code, now=clock())
    assert len(view.team_totals) == 2
    assert all(total == 100.0 for _, total in view.team_totals)


def test_registry_mekanik_lengkap():
    assert set(config.MECHANICS) == {"quiz", "survival", "kubu"}
    assert "sabotage" not in config.ALL_MECHANICS and "speed" not in config.ALL_MECHANICS
    for name in config.ALL_MECHANICS:
        assert build_mechanic(name).name == name
    with pytest.raises(ValueError):
        build_mechanic("tidak-ada")
