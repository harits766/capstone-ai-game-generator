from streamlit.testing.v1 import AppTest
from pathlib import Path

import pytest
from engine import library

APP = Path(__file__).resolve().parent.parent / "app.py"

def test_buat_manual_library_kuis_kilat_isi_default_dan_buka_room():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    at.sidebar.radio(key="nav").set_value("Buat Manual").run()
    assert not at.exception
    games = library.load_library()
    kuis = next(g for g in games if g.game_id == "kuis_kilat")
    at.selectbox(key="manual-library").set_value(kuis).run()
    assert not at.exception
    assert at.slider(key="manual-seconds").value == 15
    assert at.slider(key="manual-players").value == 30
    next(b for b in at.button if getattr(b, "key", None) == "manual-fill-sample").click().run()
    create = next(b for b in at.button if getattr(b, "key", None) == "manual-create")
    assert not create.disabled
    create.click().run()
    assert not at.exception
    assert at.query_params.get("room")


def test_library_undercover_isi_bank_konten_dan_buka_room():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    at.sidebar.radio(key="nav").set_value("Buat Manual").run()
    undercover = next(g for g in library.load_library() if g.game_id == "undercover")
    at.selectbox(key="manual-library").set_value(undercover).run()
    assert not at.exception
    assert not any("belum punya mekanik" in w.value for w in at.warning)
    next(b for b in at.button if getattr(b, "key", None) == "manual-fill-bank").click().run()
    text = at.text_area(key="manual-questions-text").value
    assert text and all(line.count("|") == 1 for line in text.splitlines())  # "kata A | kata B"
    create = next(b for b in at.button if getattr(b, "key", None) == "manual-create")
    assert not create.disabled
    create.click().run()
    assert not at.exception
    assert at.query_params.get("room")



def _open_library_room(game_id: str):
    from core.contracts import RoomSpec
    from engine import game_content
    from ui import state

    game = next(g for g in library.load_library() if g.game_id == game_id)
    spec = RoomSpec(game=game.to_card(), questions=tuple(game_content.load(game_id)[:3]),
                    seconds_per_round=60, title=game.name)
    store = state.get_store()
    room = store.create_room(spec)
    return store, room


def _player_page(code: str, pid: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["room"] = code
    at.query_params["pid"] = pid
    at.session_state[f"pid-{code}"] = pid
    return at.run()


def _host_page(code: str, token: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["room"] = code
    at.query_params["host"] = token
    at.session_state[f"host-token-{code}"] = token
    return at.run()


def test_satu_frekuensi_di_hp_ketik_jawaban_dan_host_gabung():
    from engine.room import Phase

    store, room = _open_library_room("satu_frekuensi")
    ids = [store.join(room.code, n)[1] for n in ("Ana", "Budi", "Cici")]
    store.start(room.code, room.host_token)
    store.advance(room.code, room.host_token)
    store.advance(room.code, room.host_token)
    at = _player_page(room.code, ids[0])
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key=f"txt-{room.code}-1-tulis").set_value("Kurma")
    next(b for b in at.button if "Kirim" in b.label).click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert store.get(room.code).inputs[ids[0]] == "Kurma"
    store.send(room.code, ids[1], "kurma!")
    view = store.send(room.code, ids[2], "Kolak")
    assert view.step == "kelompok"
    host = _host_page(room.code, room.host_token)
    assert not host.exception, [e.value for e in host.exception]
    assert any("Kolak" in m.value for m in host.markdown)
    view = store.advance(room.code, room.host_token)
    assert view.phase is Phase.REVEAL and view.last_result.deltas == {ids[0]: 5, ids[1]: 5}
    assert not _player_page(room.code, ids[0]).exception


def test_tabu_di_hp_penjelas_tekan_bener():
    store, room = _open_library_room("tabu_kilat")
    ids = [store.join(room.code, n)[1] for n in ("Ana", "Budi", "Cici", "Dedi")]
    store.start(room.code, room.host_token)
    store.advance(room.code, room.host_token)
    store.advance(room.code, room.host_token)
    r = store.get(room.code)
    ex = r.mechanic.explainer_id
    at = _player_page(room.code, ex)
    assert not at.exception, [e.value for e in at.exception]
    next(b for b in at.button if "BENER" in b.label).click().run()
    assert r.mechanic.got == 1
    assert not _host_page(room.code, room.host_token).exception


@pytest.mark.parametrize("game_id", ["gelombang_pikiran", "undercover", "kuis_kilat"])
def test_halaman_host_dan_peserta_tanpa_error(game_id):
    store, room = _open_library_room(game_id)
    ids = [store.join(room.code, n)[1] for n in ("Ana", "Budi", "Cici", "Dedi", "Eka", "Fani")]
    store.start(room.code, room.host_token)
    store.advance(room.code, room.host_token)
    for _ in range(2):
        for pid in ids[:2]:
            assert not _player_page(room.code, pid).exception
        assert not _host_page(room.code, room.host_token).exception
        store.advance(room.code, room.host_token)


def test_feedback_di_hp_peserta_dan_host_saat_game_selesai():
    from engine.room import Phase
    from ui import state

    store, room = _open_library_room("kuis_kilat")
    ids = [store.join(room.code, n)[1] for n in ("Ana", "Budi")]
    store.start(room.code, room.host_token)
    store.end(room.code, room.host_token)
    assert store.view(room.code).phase is Phase.FINAL
    at = _player_page(room.code, ids[0])
    assert not at.exception, [e.value for e in at.exception]
    at.text_area(key=f"fb-kom-{room.code}-{ids[0]}").set_value("Seru banget, cek http://x.com")
    next(b for b in at.button if "Kirim feedback" in b.label).click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Makasih" in s.value for s in at.success)
    rows = state.get_feedback_store().rows()
    mine = [r for r in rows if r["room_code"] == room.code]
    assert len(mine) == 1 and mine[0]["role"] == "peserta" and mine[0]["game_id"] == "kuis_kilat"
    assert "[link dihapus]" in mine[0]["komentar"]
    host = _host_page(room.code, room.host_token)
    assert not host.exception and any("Kirim feedback" in b.label for b in host.button)
