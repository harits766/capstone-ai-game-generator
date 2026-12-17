"""Uji 4 mekanik game library: Tabu Kilat, Satu Frekuensi, Undercover, Gelombang Pikiran."""
from __future__ import annotations

import pytest

from core import config
from core.contracts import GameCard, RoomSpec, ValidationError
from engine import game_content, library
from engine.room import Phase
from ui import specs

LIB = {g.game_id: g for g in library.load_library()}


def _start(store, clock, game_id, n_players=6, rounds=3):
    game = LIB[game_id]
    spec = RoomSpec(game=game.to_card(), questions=tuple(game_content.load(game_id)[:rounds]),
                    seconds_per_round=30, title=game.name)
    room = store.create_room(spec, now=clock())
    ids = [store.join(room.code, f"P{i}", now=clock())[1] for i in range(n_players)]
    store.start(room.code, room.host_token, now=clock())
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.phase is Phase.QUESTION
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.phase is Phase.ANSWER
    return room, ids, view


def _answer_all(store, clock, room, view, pick):
    for pid in [p.id for p in view.players]:
        if pid in view.spectators:
            with pytest.raises(ValidationError):
                store.submit(room.code, pid, 0, now=clock())
            continue
        store.submit(room.code, pid, pick(pid), now=clock())
    return store.view(room.code, now=clock())


@pytest.mark.parametrize("game_id", list(LIB))
def test_bank_konten_cukup_untuk_room(game_id):
    if not LIB[game_id].uses_content_bank:
        assert not game_content.available(game_id)
        return
    items = game_content.load(game_id)
    assert len(items) >= config.MAX_ROUNDS
    text = game_content.to_manual_text(items[:3])
    parsed, errors = specs.parse_manual_questions(text)
    assert errors == [] and [q.secret for q in parsed] == [q.secret for q in items[:3]]


def test_tabu_pemandu_lihat_kata_dan_tidak_menjawab(store, clock):
    room, ids, view = _start(store, clock, "tabu_kilat")
    assert len(view.spectators) == 1
    guide = view.spectators[0]
    q = view.question
    assert q.answer in view.notes[guide] and q.secret in view.notes[guide]
    assert set(view.notes) == {guide}
    real = store.get(room.code)
    guide_team = real.players[guide].team
    view = _answer_all(store, clock, room, view, lambda pid: q.answer_index)
    assert view.phase is Phase.REVEAL
    deltas = view.last_result.deltas
    for pid, player in real.players.items():
        if pid == guide:
            continue
        expected = config.POINTS_CORRECT if player.team == guide_team else 50
        assert deltas[pid] == expected
    assert deltas[guide] > 0
    assert sum(real.team_totals.values()) > 0


def test_satu_frekuensi_poin_untuk_mayoritas(store, clock):
    room, ids, view = _start(store, clock, "satu_frekuensi")
    assert view.spectators == ()
    order = [p.id for p in view.players]
    picks = {pid: (2 if i < 4 else 0) for i, pid in enumerate(order)}
    view = _answer_all(store, clock, room, view, lambda pid: picks[pid])
    result = view.last_result
    assert result.reveal_index == 2 and result.highlight_index == 2
    assert {pid for pid, d in result.deltas.items() if d} == {p for p, v in picks.items() if v == 2}


def test_undercover_kata_berbeda_dan_skor(store, clock):
    room, ids, view = _start(store, clock, "undercover")
    q = view.question
    assert len(view.notes) == len(ids) and view.spectators == ()
    uc = store.get(room.code).mechanic.undercover_id
    assert q.answer in view.notes[uc]
    assert all(q.secret in note for pid, note in view.notes.items() if pid != uc)
    civ_idx = q.options.index(q.secret)
    # semua warga menebak benar, penyusup juga memilih kata warga -> dua-duanya dapat poin
    view = _answer_all(store, clock, room, view,
                       lambda pid: civ_idx if pid == uc else q.answer_index)
    deltas = view.last_result.deltas
    assert deltas[uc] == config.UNDERCOVER_POINTS
    assert all(deltas[pid] == config.POINTS_CORRECT for pid in ids if pid != uc)


def test_undercover_ketahuan_tanpa_poin(store, clock):
    room, ids, view = _start(store, clock, "undercover")
    q = view.question
    uc = store.get(room.code).mechanic.undercover_id
    wrong = next(i for i in range(len(q.options)) if q.options[i] != q.secret and i != q.answer_index)
    view = _answer_all(store, clock, room, view,
                       lambda pid: wrong if pid == uc else q.answer_index)
    assert uc not in view.last_result.deltas
    assert "ketahuan" in view.last_result.note


def test_gelombang_tepat_dan_dekat(store, clock):
    room, ids, view = _start(store, clock, "gelombang_pikiran")
    guide = view.spectators[0]
    q = view.question
    assert q.answer in view.notes[guide]
    guessers = [p.id for p in view.players if p.id != guide]
    near = q.answer_index - 1 if q.answer_index > 0 else q.answer_index + 1
    far = 0 if q.answer_index >= 3 else 4
    plan = {guessers[0]: q.answer_index, guessers[1]: near}
    view = _answer_all(store, clock, room, view, lambda pid: plan.get(pid, far))
    d = view.last_result.deltas
    assert d[guessers[0]] == config.POINTS_CORRECT
    assert d[guessers[1]] == config.NEAR_MISS_POINTS
    assert d[guide] == 2 * config.GUIDE_POINTS_PER_HIT
    assert guessers[2] not in d


def test_pemandu_bergilir_antar_kubu(store, clock):
    room, ids, view = _start(store, clock, "tabu_kilat", rounds=4)
    real = store.get(room.code)
    teams = []
    for _ in range(4):
        guide = store.view(room.code, now=clock()).spectators[0]
        teams.append(real.players[guide].team)
        for _ in range(4):  # answer -> reveal -> score -> question -> answer
            v = store.advance(room.code, room.host_token, now=clock())
            if v.phase is Phase.ANSWER or v.phase is Phase.FINAL:
                break
    assert teams[:2] == [0, 1] and teams[2:4] == [0, 1]


def test_custom_tidak_boleh_pakai_mekanik_library():
    from core.contracts import validate_custom_game

    card = GameCard("c", "Custom", "tabu", "x", ("a", "b", "c", "d"), is_custom=True)
    assert any("5 mekanik" in p for p in validate_custom_game(card))
