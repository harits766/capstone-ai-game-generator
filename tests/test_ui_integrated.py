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
    from tests.apppages import open_page

    return open_page(label)


def test_halaman_model_menampilkan_metrik_ml():
    at = _page("Model")
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe, "tabel model tren & daya tarik harus tampil"


def test_halaman_tren_menampilkan_skor_ml():
    at = _page("Tren")
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe


def test_chat_game_master_planner_cadangan_menyiapkan_room():
    at = _page("Buat Game")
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


def test_buat_game_seperti_solo_contoh_prompt_dan_form_cepat():
    at = _page("Buat Game")
    assert any("AI Game Generator" in m.value for m in at.markdown)  # hero
    next(b for b in at.button if getattr(b, "key", None) == "chat-ex-1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "chat-open-room" in [getattr(b, "key", None) for b in at.button]
    next(b for b in at.button if getattr(b, "key", None) == "chat-reset").click().run()
    assert not at.chat_message


def test_buat_game_tolak_topik_di_luar_game():
    at = _page("Buat Game")
    at.chat_input[0].set_value("buatin kode python buat scraping dong").run()
    assert not at.exception
    assert "chat-open-room" not in [getattr(b, "key", None) for b in at.button]
    assert any("urusan game" in m.value for m in at.markdown)


def test_admin_ground_truth():
    at = _page("Ground Truth")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Verdict" in s.value for s in at.success) or at.error


def test_ground_truth_dari_data_asli():
    from models import ground_truth
    snap = ground_truth.snapshot()
    assert snap["verdict"] in ("STABIL", "BERUBAH") and len(snap["top3"].split(", ")) == 3
    assert 0 <= snap["overlap"] <= 3 and snap["integrity_ok"]
    assert "GROUND TRUTH" in ground_truth.to_markdown(snap)


def test_admin_feedback_dan_alert():
    at = _page("Feedback & Alert")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Alert" in m.value for m in at.markdown)
    assert at.error or at.warning or at.info or at.success  # alert drift/data basi/belum ada feedback


def test_chip_kategori_game_sudah_dihapus():
    at = _page("Buat Game")
    assert not any("Slot custom" in m.value or "gamechips" in m.value for m in at.markdown)


def test_chat_prompt_tampil_dan_proses_agent_terlihat():
    at = _page("Buat Game")
    at.chat_input[0].set_value("arisan 8 orang 15 menit").run()
    assert not at.exception, [e.value for e in at.exception]
    roles = [m.name for m in at.chat_message]
    assert roles[:2] == ["user", "assistant"]
    assert at.chat_message[0].markdown[0].value == "arisan 8 orang 15 menit"
    proses = [e for e in at.expander if "Proses Game Master" in e.label]
    assert proses, "langkah proses agent harus bisa dibuka di bawah jawaban"
    text = "\n".join(m.value for m in proses[0].markdown)
    assert "guardrail" in text and "planner cadangan" in text and "Siapkan room" in text


def test_game_custom_rancang_mengisi_form_dan_tampil():
    """Bug live: hasil 'Rancang game' tidak pernah muncul karena widget ber-key mengabaikan value=."""
    at = _page("Game Custom")
    at.text_input(key="custom-title").set_value("judul lama").run()  # form sudah pernah diisi
    at.text_area(key="custom-idea").set_value("Kuis bank sampah dengan satu penyusup").run()
    at.button(key="custom-design").click().run()
    assert not at.exception, [e.value for e in at.exception]
    title = at.text_input(key="custom-title").value
    assert title and title != "judul lama"
    assert len(at.text_area(key="custom-rules").value.splitlines()) >= 4
    assert any("Hasil rancangan" in m.value for m in at.markdown)
    assert not at.warning, [w.value for w in at.warning]  # langsung lolos aturan kunci
    save = at.button(key="custom-save")
    assert not save.disabled
    save.click().run()
    assert any("Slot custom sekarang" in m.value for m in at.markdown)
