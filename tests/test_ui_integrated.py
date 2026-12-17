"""Halaman Streamlit setelah integrations.py menyambung bagian ML."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from models.ranker import artifacts_ready

APP = str(Path(__file__).resolve().parents[1] / "app.py")

pytestmark = pytest.mark.skipif(not artifacts_ready(), reason="jalankan python -m models.train")


@pytest.fixture(autouse=True)
def _cache_bersih():
    import streamlit as st

    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def _page(label: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.radio(key="nav").set_value(label).run()
    return at


def test_halaman_model_menampilkan_metrik_ml():
    at = _page("Model")
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe, "tabel model tren & daya tarik harus tampil"


def test_halaman_tren_menampilkan_skor_ml():
    at = _page("Tren")
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe


def test_chat_game_master_planner_cadangan_menyiapkan_room():
    at = _page("Chat dengan Game Master")
    assert not at.exception, [e.value for e in at.exception]
    assert at.chat_input, "agent tersambung: kolom chat harus muncul"
    at.chat_input[0].set_value("arisan 8 orang 15 menit").run()
    assert not at.exception, [e.value for e in at.exception]
    keys = [getattr(b, "key", None) for b in at.button]
    assert "chat-open-room" in keys
    next(b for b in at.button if getattr(b, "key", None) == "chat-open-room").click().run()
    assert not at.exception
    assert at.query_params.get("room")


def test_game_custom_dirancang_tanpa_llm():
    at = _page("Game Custom")
    assert not at.exception, [e.value for e in at.exception]
