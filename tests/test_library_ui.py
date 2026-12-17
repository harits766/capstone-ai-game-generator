from streamlit.testing.v1 import AppTest
from pathlib import Path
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
    assert "#" in at.text_area(key="manual-questions-text").value
    create = next(b for b in at.button if getattr(b, "key", None) == "manual-create")
    assert not create.disabled
    create.click().run()
    assert not at.exception
    assert at.query_params.get("room")

