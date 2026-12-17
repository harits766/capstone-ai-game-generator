"""Kontrol host: jeda/lanjut, tambah/kurangi waktu, durasi per ronde, menu kembali."""
from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from core import config
from core.contracts import ValidationError
from engine.room import Phase
from tests.conftest import make_spec
from tests.test_e2e_app import _find, _player, host_app  # noqa: F401  (fixture)
from ui import state


def _answer_phase(store, clock, seconds=20, mechanic="quiz"):
    room = store.create_room(make_spec(mechanic, 3, seconds), now=clock())
    ids = []
    for i in range(3):
        _, pid = store.join(room.code, f"P{i}", now=clock())
        ids.append(pid)
    store.start(room.code, room.host_token, now=clock())
    store.advance(room.code, room.host_token, now=clock())  # brief -> question
    view = store.advance(room.code, room.host_token, now=clock())  # question -> answer
    assert view.phase == Phase.ANSWER
    return room, ids


def test_jeda_membekukan_timer_dan_menolak_jawaban(store, clock):
    room, ids = _answer_phase(store, clock)
    clock.t += 5
    view = store.control(room.code, room.host_token, "pause")
    assert view.paused and view.seconds_left == 15
    clock.t += 300  # lama dijeda: fase tidak maju
    store.tick_all()
    view = store.view(room.code)
    assert view.phase == Phase.ANSWER and view.seconds_left == 15
    with pytest.raises(ValidationError):
        q = view.question
        store.submit(room.code, ids[0], q.answer_index)
    view = store.control(room.code, room.host_token, "resume")
    assert not view.paused and view.seconds_left == 15
    store.submit(room.code, ids[0], view.question.answer_index)


def test_waktu_jeda_tidak_menambah_poin_kecepatan(store, clock):
    room, ids = _answer_phase(store, clock, mechanic="kuis")
    q = store.view(room.code).question
    clock.t += 10
    store.submit(room.code, ids[0], q.answer_index)  # sisa 10 dari 20 detik
    store.control(room.code, room.host_token, "pause")
    clock.t += 500
    store.control(room.code, room.host_token, "resume")
    view = store.advance(room.code, room.host_token)  # tutup jawaban
    me = next(p for p in view.players if p.id == ids[0])
    assert me.score == 10 + round(10 * 0.5)  # sama seperti tanpa jeda


def test_tambah_kurang_waktu(store, clock):
    room, _ = _answer_phase(store, clock)
    view = store.control(room.code, room.host_token, "add_time", 30)
    assert view.seconds_left == 50 and view.step_seconds == 50
    view = store.control(room.code, room.host_token, "add_time", -10)
    assert view.seconds_left == 40
    view = store.control(room.code, room.host_token, "add_time", -100)
    assert view.seconds_left >= 1  # tidak pernah negatif
    store.control(room.code, room.host_token, "pause")
    view = store.control(room.code, room.host_token, "add_time", 10)
    assert view.paused and view.seconds_left >= 11
    with pytest.raises(ValidationError):
        store.control(room.code, room.host_token, "add_time", 0)


def test_durasi_per_ronde_berlaku_ronde_berikutnya(store, clock):
    room, _ = _answer_phase(store, clock)
    view = store.control(room.code, room.host_token, "round_seconds", 45)
    assert view.seconds_per_round == 45
    assert view.seconds_left == 20  # ronde berjalan tidak berubah
    for _ in range(4):  # answer -> reveal -> score -> question ronde 2 -> answer
        view = store.advance(room.code, room.host_token)
    assert view.phase == Phase.ANSWER and view.round_no == 2 and view.seconds_left == 45
    view = store.control(room.code, room.host_token, "round_seconds", 999)
    assert view.seconds_per_round == config.MAX_SECONDS_PER_ROUND


def test_kontrol_hanya_untuk_host(store, clock):
    room, _ = _answer_phase(store, clock)
    with pytest.raises(ValidationError):
        store.control(room.code, "bukan-token", "pause")
    with pytest.raises(ValidationError):
        store.control(room.code, room.host_token, "resume")  # belum dijeda


def test_ui_host_jeda_tambah_waktu_dan_kembali_ke_chatbot(host_app):  # noqa: F811
    at, code, token = host_app
    for name in ("Ani", "Budi"):
        _player(code, name)
    store = state.get_store()
    store.start(code, token)
    at.run()
    _find(at.button, f"pause-{code}").click().run()
    assert store.view(code).paused
    assert any("dijeda" in m.value.lower() for m in at.info)
    _find(at.button, f"resume-{code}").click().run()
    assert not store.view(code).paused
    before = store.view(code).seconds_left
    _find(at.button, f"add-{code}-30").click().run()
    assert store.view(code).seconds_left >= before + 25
    _find(at.number_input, f"dur-{code}").set_value(60).run()
    _find(at.button, f"dur-save-{code}").click().run()
    assert store.view(code).seconds_per_round == 60
    # Menu: balik ke chatbot, room tetap jalan dan bisa dibuka lagi dari sidebar.
    _find(at.button, f"nav-chat-{code}").click().run()
    assert "room" not in dict(at.query_params)
    assert at.sidebar.radio(key="nav").value == "Buat Game"
    _find(at.sidebar.button, f"back-room-{code}").click().run()
    assert dict(at.query_params).get("room") == code
    assert any(f"Host · room `{code}`" in m.value for m in at.markdown)
