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
