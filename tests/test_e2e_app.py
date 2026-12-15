"""Uji E2E headless: host + 2 peserta memainkan satu sesi penuh sampai final.

Memakai streamlit.testing.v1.AppTest, jadi halaman Streamlit benar-benar dijalankan
(tanpa browser). Store room dibagi lewat st.cache_resource di dalam proses yang sama,
persis seperti satu proses Streamlit Cloud melayani banyak HP.

Soal diisi host lewat form manual: app tidak punya soal bawaan dan tidak
mengarang soal selama chain pembuat soal (bagian GenAI) belum ada.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import config
from engine.room import Phase
from ui import state

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TIMEOUT = 60

QUESTIONS_TEXT = "\n".join([
    "Ibu kota Jawa Barat? | Bandung | Bogor | Cirebon | Bekasi | 1",
    "Pancasila punya berapa sila? | 4 | 5 | 6 | 7 | 2",
    "Lagu kebangsaan Indonesia? | Garuda Pancasila | Indonesia Raya | Tanah Airku | Bagimu Negeri | 2",
])


def _find(elements, key):
    for element in elements:
        if getattr(element, "key", None) == key:
            return element
    raise AssertionError(f"widget '{key}' tidak ada. Ada: {[getattr(e, 'key', None) for e in elements]}")


def _host_room(at: AppTest) -> str:
    qp = dict(at.query_params)
    assert "room" in qp, f"room tidak terbuka; query params: {qp}"
    return qp["room"]


def _phase(code: str) -> Phase:
    return state.get_store().view(code).phase


def _advance_host(at: AppTest, code: str) -> None:
    """Refresh halaman host lalu klik tombol yang sesuai fase sekarang."""
    at.run()
    phase = _phase(code)
    buttons = {getattr(b, "key", None): b for b in at.button}
    mapping = {
        Phase.LOBBY: f"start-{code}",
        Phase.BRIEF: f"brief-{code}",
        Phase.QUESTION: f"open-{code}",
        Phase.ANSWER: f"close-{code}",
        Phase.REVEAL: f"reveal-{code}",
        Phase.SCORE: f"score-{code}",
    }
    key = mapping.get(phase)
    if key and key in buttons:
        buttons[key].click().run()


@pytest.fixture()
def host_app() -> tuple[AppTest, str, str]:
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.run()
    at.sidebar.radio(key="nav").set_value("Buat Manual").run()
    at.slider(key="manual-seconds").set_value(120).run()
    at.text_area(key="manual-questions-text").set_value(QUESTIONS_TEXT).run()
    create = _find(at.button, "manual-create")
    assert not create.disabled, "tombol Buka room harus aktif setelah 3 soal ditulis"
    create.click().run()
    code = _host_room(at)
    token = dict(at.query_params)["host"]
    return at, code, token


def _player(code: str, name: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.query_params["room"] = code
    at.run()
    _find(at.text_input, f"name-{code}").set_value(name)
    _find(at.button, f"join-{code}").click().run()
    return at


def test_room_manual_memakai_mekanik_engine_default_kuis(host_app):
    _, code, _ = host_app
    view = state.get_store().view(code)
    assert view.mechanic == "quiz"
    assert view.mechanic not in config.ASSUMED_MECHANICS
    assert view.total_rounds == 3
    assert view.question is None  # belum mulai


def test_sesi_penuh_host_dan_dua_peserta(host_app):
    at_host, code, token = host_app
    store = state.get_store()

    ana = _player(code, "Ana")
    budi = _player(code, "Budi")
    assert len(store.view(code).players) == 2

    at_host.run()
    _advance_host(at_host, code)  # lobby -> brief
    assert _phase(code) is Phase.BRIEF
    _advance_host(at_host, code)  # brief -> question
    assert _phase(code) is Phase.QUESTION

    correct_ids = {"Ana": True, "Budi": False}
    rounds_played = 0
    for round_no in range(1, 4):
        _advance_host(at_host, code)  # question -> answer
        assert _phase(code) is Phase.ANSWER
        view = store.view(code)
        q = view.question
        for app, name in ((ana, "Ana"), (budi, "Budi")):
            app.run()
            idx = q.answer_index if correct_ids[name] else (q.answer_index + 1) % len(q.options)
            _find(app.button, f"ans-{code}-{round_no}-{idx}").click().run()
        view = store.view(code)
        assert view.phase is Phase.REVEAL, f"setelah semua menjawab harus reveal, dapat {view.phase}"
        assert view.answered_count == 2
        rounds_played += 1

        _advance_host(at_host, code)  # reveal -> score
        assert _phase(code) is Phase.SCORE
        _advance_host(at_host, code)  # score -> ronde berikutnya / final

    assert rounds_played == 3
    assert _phase(code) is Phase.FINAL

    at_host.run()
    text = "\n".join(m.value for m in at_host.markdown)
    assert "Game selesai" in text
    assert "Ana — 300 poin" in text

    scores = {p.name: p.score for p in store.view(code).players}
    assert scores == {"Ana": 3 * config.POINTS_CORRECT, "Budi": 0}

    # Peserta melihat halaman final dan skornya
    ana.run()
    ana_text = "\n".join(m.value for m in ana.markdown)
    assert "Selesai · peringkat 1" in ana_text
    assert "300 poin" in ana_text


def test_peserta_tidak_bisa_join_dua_nama_sama(host_app):
    at_host, code, _ = host_app
    _player(code, "Ana")
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.query_params["room"] = code
    at.run()
    _find(at.text_input, f"name-{code}").set_value("Ana")
    _find(at.button, f"join-{code}").click().run()
    assert any("sudah dipakai" in e.value for e in at.error), [e.value for e in at.error]


def test_room_tidak_ditemukan():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.query_params["room"] = "ZZZZZ"
    at.run()
    assert any("tidak ditemukan" in e.value for e in at.error)
