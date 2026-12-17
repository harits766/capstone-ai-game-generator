"""Uji 5 mekanik game library versi solo (Sigmagenk Arena): Kuis Kilat, Tabu Kilat,
Satu Frekuensi, Undercover, Gelombang Pikiran."""
from __future__ import annotations

import pytest

from core import config
from core.contracts import RoomSpec, ValidationError
from engine import game_content, library
from engine.mechanics import gelombang, roles
from engine.room import Phase
from ui import specs

LIB = {g.game_id: g for g in library.load_library()}


def _start(store, clock, game_id, n_players=6, rounds=3, seconds=30):
    game = LIB[game_id]
    spec = RoomSpec(game=game.to_card(), questions=tuple(game_content.load(game_id)[:rounds]),
                    seconds_per_round=seconds, title=game.name)
    room = store.create_room(spec, now=clock())
    ids = [store.join(room.code, f"P{i}", now=clock())[1] for i in range(n_players)]
    store.start(room.code, room.host_token, now=clock())
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.phase is Phase.QUESTION
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.phase is Phase.ANSWER
    return store.get(room.code), ids, view


def _scores(view):
    return {p.id: p.score for p in view.players}


def test_semua_game_katalog_bisa_dimainkan_dan_punya_bank():
    assert set(LIB) == set(library.PLAYABLE_MECHANIC)
    for gid, game in LIB.items():
        assert game.playable and game.mechanic in config.LIBRARY_MECHANICS
        assert game_content.available(gid) and len(game_content.load(gid)) >= 15


def test_bank_konten_sama_dengan_solo():
    assert len(game_content.load("kuis_kilat")) == 32
    assert len(game_content.load("tabu_kilat")) == 40
    assert len(game_content.load("satu_frekuensi")) == 28
    assert len(game_content.load("undercover")) == 25
    assert len(game_content.load("gelombang_pikiran")) == 20
    tabu = game_content.load("tabu_kilat")[0]
    assert tabu.prompt == "Skripsi" and len(tabu.options) == 4


def test_kuis_kilat_poin_kecepatan_dan_streak(store, clock):
    room, ids, view = _start(store, clock, "kuis_kilat", n_players=3, seconds=20)
    q = room.question()
    store.submit(room.code, ids[0], q.answer_index, now=clock())          # cepat
    clock.advance(10)
    store.submit(room.code, ids[1], q.answer_index, now=clock())          # setengah waktu
    view = store.submit(room.code, ids[2], (q.answer_index + 1) % len(q.options), now=clock())
    assert view.phase is Phase.REVEAL
    d = view.last_result.deltas
    assert d[ids[0]] == 20 and d[ids[1]] == 15 and ids[2] not in d
    assert view.has_teams and sum(t for _, t in view.team_totals) == 35
    # ronde 2: streak +2 untuk yang benar beruntun
    store.advance(room.code, room.host_token, now=clock())
    store.advance(room.code, room.host_token, now=clock())
    store.advance(room.code, room.host_token, now=clock())
    q2 = room.question()
    for pid in ids:
        store.submit(room.code, pid, q2.answer_index, now=clock())
    d2 = store.view(room.code, now=clock()).last_result.deltas
    assert d2[ids[0]] == 22 and d2[ids[2]] == 20


def test_tabu_penjelas_bener_skip_buzz(store, clock):
    room, ids, view = _start(store, clock, "tabu_kilat", n_players=4, rounds=10, seconds=60)
    m = room.mechanic
    ex, bz = m.explainer_id, m.buzzer_id
    assert room.players[ex].team != room.players[bz].team
    assert view.panels[ex].kind == "actions" and view.panels[bz].options == (("buzz", "🚨 BUZZ!"),)
    guesser = next(p for p in ids if p != ex and room.players[p].team == room.players[ex].team)
    assert view.panels[guesser].kind == "wait" and room.question().prompt not in " ".join(
        view.panels[guesser].lines)  # kubu penebak tidak lihat kartu
    card1 = room.question().prompt
    store.act(room.code, ex, "ok", arg=0, now=clock())
    assert room.question().prompt != card1
    store.act(room.code, ex, "ok", arg=0, now=clock())           # ketukan ganda kartu lama: diabaikan
    store.act(room.code, ex, "ok", arg=1, now=clock())
    clock.advance(2)
    store.act(room.code, bz, "buzz", arg=2, now=clock())
    store.act(room.code, bz, "buzz", arg=3, now=clock())         # < 1.5 dtk: diabaikan
    clock.advance(2)
    store.act(room.code, ex, "skip", arg=3, now=clock())
    with pytest.raises(ValidationError):
        store.act(room.code, guesser, "ok", arg=4, now=clock())
    with pytest.raises(ValidationError):
        store.act(room.code, ex, "buzz", arg=4, now=clock())
    clock.advance(60)
    store.tick_all(now=clock())
    view = store.view(room.code, now=clock())
    assert view.phase is Phase.REVEAL
    d = view.last_result.deltas
    assert d[ex] == 2 * 3 - 1 * 2 and d[bz] == 2
    assert m.total_rounds(room) == 2


def test_tabu_giliran_bergantian_kubu(store, clock):
    room, ids, _ = _start(store, clock, "tabu_kilat", n_players=4, rounds=10, seconds=60)
    first = room.players[room.mechanic.explainer_id].team
    for _ in range(3):
        store.advance(room.code, room.host_token, now=clock())
    assert room.round_no == 2
    assert room.players[room.mechanic.explainer_id].team != first


def test_satu_frekuensi_kelompok_gabung_dan_poin(store, clock):
    room, ids, view = _start(store, clock, "satu_frekuensi", n_players=5)
    assert view.panels[ids[0]].kind == "text"
    answers = ["Nasi Telur", "nasi telur!", "Mie", "Mi", "Roti"]
    for pid, a in zip(ids, answers):
        view = store.send(room.code, pid, a, now=clock())
    assert view.phase is Phase.ANSWER and view.step == "kelompok"
    keys = [k for k, _ in view.board.merge_options]
    assert len(keys) == 4  # "Nasi Telur" & "nasi telur!" sudah satu kelompok
    with pytest.raises(ValidationError):
        store.send(room.code, ids[0], "lagi", now=clock())
    store.host_act(room.code, room.host_token, "merge", ["mie", "mi"], now=clock())
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.phase is Phase.REVEAL
    d = view.last_result.deltas
    assert d == {ids[0]: 3, ids[1]: 3, ids[2]: 3, ids[3]: 3}  # dua kelompok seri -> 3 poin


def test_satu_frekuensi_menang_sendiri_lima_poin(store, clock):
    room, ids, _ = _start(store, clock, "satu_frekuensi", n_players=3)
    for pid, a in zip(ids, ["Kurma", "kurma", "Kolak"]):
        store.send(room.code, pid, a, now=clock())
    view = store.advance(room.code, room.host_token, now=clock())
    assert view.last_result.deltas == {ids[0]: 5, ids[1]: 5}


def test_gelombang_clue_slider_curi(store, clock):
    room, ids, view = _start(store, clock, "gelombang_pikiran", n_players=6)
    m = room.mechanic
    psy = m.psychic_id
    assert view.step == "clue" and view.panels[psy].kind == "text"
    assert str(m.target) in " ".join(view.panels[psy].lines)
    other = next(p for p in ids if p != psy)
    assert str(m.target) not in " ".join(view.panels[other].lines)
    view = store.send(room.code, psy, "teh manis", now=clock())
    assert view.step == "tebak"
    guessers = [p for p in ids if room.players[p].team == m.team and p != psy]
    stealers = [p for p in ids if room.players[p].team != m.team]
    target = m.target
    store.send(room.code, guessers[0], target + 2 if target <= 90 else target - 2, now=clock())
    store.send(room.code, guessers[0], target, now=clock())   # slider boleh digeser ulang
    for pid in guessers[1:]:
        view = store.send(room.code, pid, target, now=clock())
    assert view.step == "curi" and m.guess == target
    for pid in stealers:
        view = store.send(room.code, pid, "L", now=clock())
    assert view.phase is Phase.REVEAL
    d = view.last_result.deltas
    assert all(d[p] == 4 for p in guessers + [psy])
    assert not any(p in d for p in stealers)  # jarak <= 4: curi tidak dapat poin


def test_gelombang_skor_zona():
    assert [gelombang.zone_points(d) for d in (0, 4, 5, 10, 11, 17, 18)] == [4, 4, 3, 3, 2, 2, 0]


def _uc(store, clock, n):
    room, ids, view = _start(store, clock, "undercover", n_players=n, seconds=60)
    m = room.mechanic
    by_role = {r: [p for p, rr in m.roles.items() if rr == r] for r in "wux"}
    return room, ids, view, m, by_role


def test_undercover_peran_dan_kartu(store, clock):
    room, ids, view, m, by_role = _uc(store, clock, 6)
    assert len(by_role["u"]) == 1 and len(by_role["x"]) == 1 and len(by_role["w"]) == 4
    assert m.words["w"] in " ".join(view.panels[by_role["w"][0]].lines)
    assert m.words["u"] in " ".join(view.panels[by_role["u"][0]].lines)
    assert "Mr. White" in " ".join(view.panels[by_role["x"][0]].lines)
    assert view.panels[ids[0]].kind == "vote"
    with pytest.raises(ValidationError):
        store.send(room.code, ids[0], ids[0], now=clock())  # tidak boleh vote diri sendiri


def test_undercover_warga_menang(store, clock):
    room, ids, view, m, by_role = _uc(store, clock, 4)
    uc = by_role["u"][0]
    for pid in ids:
        if pid != uc:
            store.send(room.code, pid, uc, now=clock())
    view = store.send(room.code, uc, by_role["w"][0], now=clock())
    assert view.phase is Phase.REVEAL and "Warga menang" in view.last_result.note
    d = view.last_result.deltas
    assert all(d[p] == 7 for p in by_role["w"]) and uc not in d


def test_undercover_seri_tidak_ada_yang_keluar_lalu_penyusup_menang(store, clock):
    room, ids, view, m, by_role = _uc(store, clock, 4)
    w = by_role["w"]
    uc = by_role["u"][0]
    # 2 vs 2 seri
    store.send(room.code, w[0], w[1], now=clock())
    store.send(room.code, w[1], w[0], now=clock())
    store.send(room.code, w[2], w[0], now=clock())
    view = store.send(room.code, uc, w[1], now=clock())
    assert view.phase is Phase.ANSWER and view.step == "vote" and len(m.alive) == 4
    # warga salah tuduh dua kali -> undercover >= warga
    for pid in m.alive:
        if pid != w[0]:
            store.send(room.code, pid, w[0], now=clock())
    store.send(room.code, w[0], w[1], now=clock())
    for pid in list(m.alive):
        if pid != w[1]:
            store.send(room.code, pid, w[1], now=clock())
    view = store.send(room.code, w[1], w[2], now=clock()) if w[1] in m.alive else store.view(room.code, now=clock())
    view = store.view(room.code, now=clock())
    assert view.phase is Phase.REVEAL and "Penyusup menang" in view.last_result.note
    assert view.last_result.deltas[uc] == 8


def test_undercover_mr_white_tebak_benar(store, clock):
    room, ids, view, m, by_role = _uc(store, clock, 6)
    white = by_role["x"][0]
    for pid in ids:
        target = white if pid != white else by_role["w"][0]
        store.send(room.code, pid, target, now=clock())
    view = store.view(room.code, now=clock())
    assert view.step == "white" and view.panels[white].kind == "text"
    view = store.send(room.code, white, m.words["w"].upper(), now=clock())
    assert view.phase is Phase.REVEAL and "Mr. White menang" in view.last_result.note
    assert view.last_result.deltas == {white: 12}


def test_undercover_host_vonis_mr_white(store, clock):
    room, ids, view, m, by_role = _uc(store, clock, 6)
    white = by_role["x"][0]
    for pid in ids:
        store.send(room.code, pid, white if pid != white else by_role["w"][0], now=clock())
    view = store.host_act(room.code, room.host_token, "white_ok", now=clock())
    assert view.phase is Phase.REVEAL and view.last_result.deltas == {white: 12}


def test_norm_samakan_jawaban():
    assert roles.norm("  Nasi-Telur!! ") == roles.norm("nasi telur") == "nasi telur"
    assert roles.norm("Café") == "cafe"


def test_teks_manual_bank_bisa_diparse_ulang():
    for gid, game in LIB.items():
        picked = game_content.sample(gid, 3, seed=1)
        text = game_content.to_lines(game.mechanic, picked)
        if game.mechanic in game_content.LINE_FORMAT:
            parsed, errors = game_content.parse_lines(game.mechanic, text)
        else:
            parsed, errors = specs.parse_manual_questions(text)
        assert not errors and [q.options for q in parsed] == [q.options for q in picked]
