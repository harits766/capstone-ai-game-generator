"""Halaman Streamlit: jalan tanpa exception dan jujur soal bagian yang belum ada."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import config, pending
from ui import state

APP = str(Path(__file__).resolve().parents[1] / "app.py")
ROOT = Path(__file__).resolve().parents[1]

PAGES = ["Chat dengan Game Master", "Buat Manual", "Game Custom", "Tren", "Model"]


@pytest.fixture(autouse=True)
def _tanpa_integrations(monkeypatch):
    """Halaman diuji dalam keadaan tanpa bagian peran lain (status "belum tersedia").

    Tampilan setelah integrations.py tersambung diuji di test_ui_integrated.py.
    """
    import streamlit as st

    monkeypatch.setitem(sys.modules, "integrations", None)
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def _page(label: str) -> AppTest:
    """Halaman host di app.py; Tren/Model/Status di admin_app.py (login otomatis)."""
    from tests.apppages import open_page

    return open_page(label)


def _text(at: AppTest) -> str:
    parts = [el.value for el in at.markdown]
    parts += [el.value for el in at.caption]
    parts += [el.value for el in at.warning]
    parts += [el.value for el in at.info]
    parts += [el.value for el in at.error]
    parts += [el.value for el in at.success]
    return "\n".join(str(p) for p in parts)


@pytest.mark.parametrize("page", PAGES)
def test_semua_halaman_render_tanpa_exception(page):
    at = _page(page)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("page,owner,path", [
    ("Tren", "Raja Rafli", "models/"),
    ("Model", "Raja Rafli", "models/"),
    ("Chat dengan Game Master", "Aisyah", "agent/"),
])
def test_halaman_menyebut_belum_tersedia_pemilik_dan_path(page, owner, path):
    text = _text(_page(page))
    assert "belum tersedia" in text.lower()
    assert owner in text
    assert path in text


def test_model_tidak_menampilkan_angka_karangan():
    at = _page("Model")
    assert not at.dataframe, "Model tidak boleh menampilkan tabel tanpa data asli"
    assert not at.metric, "Model tidak boleh menampilkan metrik tanpa data asli"


def test_tren_memakai_data_asli_5_game_tanpa_ranking_karangan():
    from engine import trend_data

    at = _page("Tren")
    summary = trend_data.latest_summary()
    assert len(summary) == 5  # 5 game library, bukan Top-10/15 game
    assert len(at.dataframe) == 1  # hanya tabel data tren mentah, tanpa tabel skor ranking
    text = _text(at)
    assert "5 game" in text and "1 slot custom" in text
    assert "Top-10" not in text and "15 game" not in text


def test_chat_tidak_membuka_room_tanpa_agent():
    at = _page("Chat dengan Game Master")
    keys = [getattr(b, "key", None) for b in at.button]
    assert "chat-open-room" not in keys
    assert not at.chat_input
    text = _text(at)
    assert "Buat Manual" in text
    assert "MISSING.md" in text


def test_buat_manual_default_mekanik_terkonfirmasi_dan_tanpa_soal_bawaan():
    at = _page("Buat Manual")
    assert at.selectbox(key="manual-game").value == 0
    games = state.playable_games()
    assert games[0].mechanic in config.MECHANICS
    assert at.radio(key="manual-source").value == "Tulis sendiri"
    assert at.text_area(key="manual-questions-text").value in ("", None)
    create = next(b for b in at.button if getattr(b, "key", None) == "manual-create")
    assert create.disabled, "tanpa soal tulisan host, room tidak boleh bisa dibuka"


def test_buat_manual_sumber_dokumen_menjelaskan_status_genai():
    at = _page("Buat Manual")
    at.radio(key="manual-source").set_value("Soal otomatis dari dokumen").run()
    assert not at.exception, [e.value for e in at.exception]
    text = _text(at)
    assert "belum tersedia" in text.lower()
    assert "Aisyah" in text


def test_mekanik_yang_belum_dikonfirmasi_pm_sudah_dihapus():
    at = _page("Buat Manual")
    rendered = " ".join(str(o) for o in at.selectbox(key="manual-game").options)
    assert "sabotage" not in rendered and "speed" not in rendered
    assert "belum dikonfirmasi PM" not in _text(at)


def test_game_custom_manual_lolos_aturan_kunci_dan_masuk_slot():
    at = _page("Game Custom")
    text = _text(at)
    assert "belum tersedia" in text.lower() and "Aisyah" in text
    at.text_input(key="custom-title").set_value("Kuis Bank Sampah").run()
    at.text_area(key="custom-rules").set_value(
        "Host membacakan soal.\nPeserta menjawab di HP.\nBenar dapat 100 poin.\n"
        "Skor tertinggi menang."
    ).run()
    save = next(b for b in at.button if getattr(b, "key", None) == "custom-save")
    assert not save.disabled
    save.click().run()
    slot = state.get_custom_slot().card
    assert slot is not None and slot.is_custom
    assert slot.mechanic == "kuis"  # seperti versi solo: game dasar dari 5 game library
    assert any(g.is_custom for g in state.playable_games())
    state.get_custom_slot().clear()


def test_game_custom_menolak_link_dan_kode_di_aturan():
    at = _page("Game Custom")
    at.text_input(key="custom-title").set_value("Game Aneh").run()
    at.text_area(key="custom-rules").set_value(
        "Host membacakan soal.\nBuka https://contoh.com dulu.\nBenar dapat poin.\nSkor tertinggi menang."
    ).run()
    save = next(b for b in at.button if getattr(b, "key", None) == "custom-save")
    assert save.disabled
    assert any("kode atau link" in w.value for w in at.warning)


def test_game_custom_menolak_aturan_kurang_dari_empat():
    at = _page("Game Custom")
    at.text_input(key="custom-title").set_value("Game Kurang Aturan").run()
    at.text_area(key="custom-rules").set_value("Aturan satu\nAturan dua").run()
    save = next(b for b in at.button if getattr(b, "key", None) == "custom-save")
    assert save.disabled
    assert any("aturan" in w.value.lower() for w in at.warning)
    assert state.get_custom_slot().card is None


def test_sidebar_host_tanpa_daftar_bagian_yang_belum_ada():
    at = _page("")
    sidebar_text = "\n".join(
        [str(el.value) for el in at.sidebar.caption] + [str(el.value) for el in at.sidebar.markdown]
    )
    assert "belum tersambung" not in sidebar_text
    assert not at.sidebar.expander
    nav = at.sidebar.radio(key="nav").options
    assert "Tren" not in nav and "Model" not in nav


def test_status_admin_mencantumkan_semua_bagian():
    at = _page("Status")
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.dataframe[0].value) == len(pending.ADAPTER_KEYS)


def test_admin_terkunci_tanpa_password():
    from streamlit.testing.v1 import AppTest

    from tests.apppages import ADMIN_APP

    at = AppTest.from_file(ADMIN_APP, default_timeout=60)
    at.run()
    assert any("ADMIN_PASSWORD" in e.value for e in at.error)
    assert not at.sidebar.radio


def test_admin_password_salah_ditolak():
    from streamlit.testing.v1 import AppTest

    from tests.apppages import ADMIN_APP

    at = AppTest.from_file(ADMIN_APP, default_timeout=60)
    at.secrets["ADMIN_PASSWORD"] = "benar"
    at.run()
    at.text_input(key="admin-password").set_value("salah")
    at.button[0].click().run()
    assert any("salah" in e.value.lower() for e in at.error)
    assert not at.sidebar.radio


def test_core_dan_engine_bebas_streamlit():
    pattern = re.compile(r"^\s*(?:import|from)\s+streamlit", re.MULTILINE)
    offenders = []
    for folder in ("core", "engine"):
        for path in (ROOT / folder).rglob("*.py"):
            if pattern.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_app_shell_tidak_import_langchain():
    """LangChain hanya boleh di folder GenAI (core/llm, agent, generator), tidak di app."""
    pattern = re.compile(r"^\s*(?:import|from)\s+langchain", re.MULTILINE)
    genai = (ROOT / "core" / "llm", ROOT / "agent", ROOT / "generator", ROOT / "tests")
    offenders = []
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts or any(g in path.parents for g in genai):
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_tidak_ada_lagi_paket_mock():
    assert not (ROOT / "mock").exists()
    pattern = re.compile(r"^\s*(?:import|from)\s+mock\b", re.MULTILINE)
    offenders = []
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_missing_md_mencatat_semua_bagian_kosong():
    doc = (ROOT / "MISSING.md").read_text(encoding="utf-8")
    for key in pending.ADAPTER_KEYS:
        part = pending.missing(key)
        assert part.owner in doc
        assert part.paths[0] in doc
        assert part.adapter in doc
    for part in pending.DOC_ONLY_PARTS:
        assert part.paths[0] in doc
