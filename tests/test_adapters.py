"""Adapter kosong, batas dokumen, dan cache soal 30 menit.

Tidak ada data tiruan: tes memakai stub milik tes sendiri, dan memastikan
implementasi default melaporkan status "belum tersedia".
"""
import pytest

from core import config, pending
from core.adapters import (
    CachedQuestionGenerator,
    Services,
    TTLCache,
    build_services,
    load_document,
)
from core.contracts import Question, ValidationError
from core.pending import PartUnavailable


class StubReader:
    def __init__(self, text: str):
        self.text = text

    def read(self, data: bytes, filename: str) -> str:
        return self.text


class StubGenerator:
    def __init__(self):
        self.calls: list[int] = []

    def generate(self, text: str, n: int, topic: str = "") -> list[Question]:
        self.calls.append(n)
        return [Question(f"Soal {i}", ("a", "b", "c", "d"), 0, source="stub") for i in range(n)]


# ------------------------------------------------------------------ pending
def test_tanpa_integrasi_semua_bagian_tim_lain_kosong(no_integrations):
    services = build_services({})
    assert isinstance(services, Services)
    assert set(services.missing) == set(pending.ADAPTER_KEYS)
    assert services.ready_keys == ()
    assert services.ai_ready is False
    for key in pending.ADAPTER_KEYS:
        assert services.has(key) is False


def test_api_key_saja_tidak_membuat_genai_tersedia(no_integrations):
    services = build_services({"GEMINI_API_KEY": "x", "OPENAI_API_KEY": "y"})
    assert services.has("agent") is False
    assert services.missing_part("agent").owner == "Aisyah"


@pytest.mark.parametrize("key", pending.ADAPTER_KEYS)
def test_setiap_bagian_kosong_menjelaskan_pemilik_dan_file(key):
    part = pending.missing(key)
    assert part.owner and part.role
    assert part.paths and all(part.paths)
    assert part.expects
    assert part.adapter
    assert part.next_step
    assert part.owner in part.status_line()
    assert part.paths[0] in part.status_line()


def test_adapter_kosong_menolak_dengan_part_unavailable(no_integrations):
    services = build_services({})
    with pytest.raises(PartUnavailable) as exc:
        services.ranker.top_games(None, 10)
    assert exc.value.missing.key == "ranker"
    with pytest.raises(PartUnavailable):
        services.trends.weekly_series()
    with pytest.raises(PartUnavailable):
        services.catalog.games()
    with pytest.raises(PartUnavailable):
        services.agent.reply("hai", [])
    with pytest.raises(PartUnavailable):
        services.designer.design("ide")
    with pytest.raises(PartUnavailable):
        services.reader.read(b"x", "a.txt")
    with pytest.raises(PartUnavailable):
        services.questions.generate("teks", 3)


def test_pesan_status_menyebut_path_dan_pemilik():
    ranker = pending.missing("ranker")
    trends = pending.missing("trends")
    assert "models/" in ranker.paths_text and "Raja Rafli" in ranker.owner
    assert "data/real/" in trends.paths_text and "Harits" in trends.owner
    assert pending.missing("catalog").owner == "Okta"


def test_integrations_rusak_tidak_menjatuhkan_app(monkeypatch):
    import importlib

    def boom(name):
        raise RuntimeError("integrations rusak")

    monkeypatch.setattr(importlib, "import_module", boom)
    services = build_services({})
    assert set(services.missing) == set(pending.ADAPTER_KEYS)


# ----------------------------------------------------------------- dokumen
def test_load_document_menolak_lebih_5mb_tanpa_memanggil_reader():
    class Exploding:
        def read(self, data, filename):
            raise AssertionError("reader tidak boleh dipanggil untuk file kebesaran")

    with pytest.raises(ValidationError) as exc:
        load_document(Exploding(), b"0" * (config.MAX_DOCUMENT_BYTES + 1), "a.txt")
    assert "5 MB" in str(exc.value)


def test_load_document_memotong_di_20000_karakter():
    result = load_document(StubReader("a" * 25_000), b"isi", "a.txt")
    assert result.truncated is True
    assert len(result.text) == config.MAX_DOCUMENT_CHARS
    assert result.original_chars == 25_000


def test_load_document_menolak_teks_kosong():
    with pytest.raises(ValidationError):
        load_document(StubReader("   "), b"isi", "a.txt")


def test_load_document_meneruskan_status_parser_belum_ada(no_integrations):
    services = build_services({})
    with pytest.raises(PartUnavailable) as exc:
        load_document(services.reader, b"isi", "a.txt")
    assert exc.value.missing.key == "reader"


# ------------------------------------------------------------------- cache
def test_cache_soal_30_menit_hanya_sekali_hitung():
    clock = [1000.0]
    inner = StubGenerator()
    gen = CachedQuestionGenerator(inner, TTLCache(config.QUESTION_CACHE_TTL_SECONDS,
                                                  clock=lambda: clock[0]))
    first = gen.generate("materi", 5)
    second = gen.generate("materi", 5)
    assert inner.calls == [5]
    assert [q.prompt for q in first] == [q.prompt for q in second]
    clock[0] += config.QUESTION_CACHE_TTL_SECONDS + 1
    gen.generate("materi", 5)
    assert inner.calls == [5, 5]


def test_cache_menjepit_jumlah_soal_ke_batas_ronde():
    inner = StubGenerator()
    gen = CachedQuestionGenerator(inner)
    assert len(gen.generate("materi", 99)) == config.MAX_ROUNDS
    assert len(gen.generate("materi", 1)) == config.MIN_ROUNDS
