"""Adapter antara App (bagian Rhama) dan bagian GenAI/ML/Data/PM.

App hanya bergantung pada Protocol di bawah. Implementasi default-nya adalah
adapter kosong di core/pending.py yang menolak dengan keterangan pemilik dan
file yang harus dibuat; app tidak pernah mengarang angka atau game.

Implementasi asli disambung lewat `build_services()`:

    Buat modul `integrations.py` di root repo dengan fungsi
    `build_overrides(keys: dict) -> dict`, yang mengembalikan sebagian dari
    {"agent", "questions", "designer", "reader", "ranker", "trends", "catalog"}.
    Kunci yang tidak dikembalikan tetap berstatus belum tersedia.

Batas dokumen (5 MB / 20.000 karakter) dan cache soal 30 menit diterapkan di
sini, jadi berlaku juga untuk implementasi asli. Tidak boleh import streamlit.
"""
from __future__ import annotations

import hashlib
import importlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, runtime_checkable

from core import config, pending
from core.contracts import AgentReply, EventProfile, GameCard, Question, ValidationError
from core.pending import MissingPart, PartUnavailable

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- Protocols
@runtime_checkable
class DocumentReader(Protocol):
    def read(self, data: bytes, filename: str) -> str:
        """Ubah file PDF/DOCX/TXT menjadi teks polos."""


@runtime_checkable
class QuestionGenerator(Protocol):
    def generate(self, text: str, n: int, topic: str = "") -> list[Question]:
        """Buat n soal dari teks dokumen (boleh kurang bila materi tidak cukup)."""


@runtime_checkable
class GameRanker(Protocol):
    def top_games(self, profile: EventProfile | None = None, n: int = 10) -> list[GameCard]:
        """Ranking library (5 game), sudah disesuaikan dengan jenis acara."""

    def model_report(self) -> dict[str, Any]:
        """Metrik model (MAE, akurasi arah, Precision@10, ROC-AUC) + metadata."""


@runtime_checkable
class TrendSource(Protocol):
    def weekly_series(self) -> dict[str, list[tuple[str, float]]]:
        """{judul game: [(tanggal ISO minggu, nilai minat), ...]}."""


@runtime_checkable
class GameCatalog(Protocol):
    def games(self) -> list[GameCard]:
        """Katalog game resmi dari PM (opsional; library 5 game sudah dibaca dari data_engineering/catalog)."""


@runtime_checkable
class CustomGameDesigner(Protocol):
    def design(self, idea: str) -> GameCard:
        """Ubah ide bebas menjadi GameCard custom (belum tentu lolos aturan kunci)."""


@runtime_checkable
class GameMasterAgent(Protocol):
    def reply(
        self,
        message: str,
        history: list[dict[str, str]],
        document_text: str = "",
        profile: EventProfile | None = None,
    ) -> AgentReply:
        """Balas pesan host di halaman chat."""


# ---------------------------------------------------------------- Documents
@dataclass(frozen=True)
class DocumentResult:
    text: str
    truncated: bool
    original_chars: int


def load_document(reader: DocumentReader, data: bytes, filename: str) -> DocumentResult:
    """Terapkan batas 5 MB dan 20.000 karakter di sekitar reader apa pun.

    Batas ukuran diperiksa sebelum reader dipanggil, jadi file kebesaran
    ditolak walaupun parser dokumen belum tersedia.
    """
    if len(data) > config.MAX_DOCUMENT_BYTES:
        raise ValidationError(
            f"Dokumen {len(data) / 1024 / 1024:.1f} MB melebihi batas 5 MB."
        )
    text = reader.read(data, filename) or ""
    text = text.strip()
    if not text:
        raise ValidationError("Dokumen kosong atau tidak bisa dibaca.")
    n = len(text)
    if n > config.MAX_DOCUMENT_CHARS:
        return DocumentResult(text[: config.MAX_DOCUMENT_CHARS], True, n)
    return DocumentResult(text, False, n)


# ---------------------------------------------------------------- TTL cache
class TTLCache:
    """Cache thread-safe sederhana. Dipakai untuk soal (TTL 30 menit)."""

    def __init__(self, ttl_seconds: float, clock: Callable[[], float] = time.time):
        self.ttl = ttl_seconds
        self._clock = clock
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires, value = item
            if self._clock() >= expires:
                del self._data[key]
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            now = self._clock()
            self._data = {k: v for k, v in self._data.items() if v[0] > now}
            self._data[key] = (now + self.ttl, value)

    def __len__(self) -> int:
        with self._lock:
            now = self._clock()
            return sum(1 for exp, _ in self._data.values() if exp > now)


class CachedQuestionGenerator:
    """Membungkus QuestionGenerator dengan cache 30 menit.

    Hasil yang gagal tidak di-cache, jadi adapter kosong tetap melaporkan
    status "belum tersedia" setiap kali dipanggil.
    """

    def __init__(self, inner: QuestionGenerator, cache: TTLCache | None = None):
        self.inner = inner
        self.cache = cache if cache is not None else TTLCache(config.QUESTION_CACHE_TTL_SECONDS)

    def generate(self, text: str, n: int, topic: str = "") -> list[Question]:
        n = config.clamp(n, config.MIN_ROUNDS, config.MAX_ROUNDS)
        key = hashlib.sha256(f"{n}|{topic}|{text}".encode("utf-8")).hexdigest()
        hit = self.cache.get(key)
        if hit is not None:
            return list(hit)
        questions = list(self.inner.generate(text, n, topic))[:n]
        self.cache.set(key, tuple(questions))
        return questions


# ---------------------------------------------------------------- Services
@dataclass
class Services:
    """Kumpulan adapter yang dipakai halaman Streamlit.

    `missing` berisi bagian yang masih kosong, lengkap dengan pemilik dan file
    yang harus dibuat. UI memeriksa `has()` sebelum memanggil adapter.
    """

    agent: GameMasterAgent
    questions: QuestionGenerator
    designer: CustomGameDesigner
    reader: DocumentReader
    ranker: GameRanker
    trends: TrendSource
    catalog: GameCatalog
    sources: dict[str, str] = field(default_factory=dict)
    missing: dict[str, MissingPart] = field(default_factory=dict)

    def has(self, name: str) -> bool:
        """True bila bagian itu sudah disambungkan ke implementasi asli."""
        return name not in self.missing

    def missing_part(self, name: str) -> MissingPart | None:
        return self.missing.get(name)

    @property
    def ai_ready(self) -> bool:
        return self.has("agent") and self.has("questions")

    @property
    def ready_keys(self) -> tuple[str, ...]:
        return tuple(k for k in pending.ADAPTER_KEYS if self.has(k))

    def missing_list(self) -> list[MissingPart]:
        return [self.missing[k] for k in pending.ADAPTER_KEYS if k in self.missing]


def build_services(keys: dict[str, str] | None = None) -> Services:
    """Rakit adapter. Tanpa integrations.py, semua bagian peran lain kosong.

    API key saja tidak membuat bagian GenAI tersedia: modul agent/generator
    milik Aisyah harus ada dan didaftarkan di integrations.py.
    """
    keys = {k: v for k, v in (keys or {}).items() if v}
    parts: dict[str, Any] = {
        name: impl() for name, impl in pending.PENDING_IMPLEMENTATIONS.items()
    }
    sources = {name: "belum tersedia" for name in pending.ADAPTER_KEYS}

    overrides: dict[str, Any] = {}
    try:
        integrations = importlib.import_module("integrations")
    except ModuleNotFoundError:
        integrations = None
    except Exception:  # integrasi rusak tidak boleh menjatuhkan app
        log.exception("integrations gagal di-import; semua bagian tetap kosong")
        integrations = None
    if integrations is not None and hasattr(integrations, "build_overrides"):
        try:
            overrides = integrations.build_overrides(keys) or {}
        except Exception:
            log.exception("integrations.build_overrides gagal; semua bagian tetap kosong")
            overrides = {}
    for name, impl in overrides.items():
        if name in sources and impl is not None:
            parts[name] = impl
            sources[name] = "integrations"

    missing = {
        name: pending.missing(name)
        for name in pending.ADAPTER_KEYS
        if sources[name] != "integrations"
    }
    return Services(
        agent=parts["agent"],
        questions=CachedQuestionGenerator(parts["questions"]),
        designer=parts["designer"],
        reader=parts["reader"],
        ranker=parts["ranker"],
        trends=parts["trends"],
        catalog=parts["catalog"],
        sources=sources,
        missing=missing,
    )


__all__ = [
    "DocumentReader", "QuestionGenerator", "GameRanker", "TrendSource", "GameCatalog",
    "CustomGameDesigner", "GameMasterAgent", "DocumentResult", "load_document", "TTLCache",
    "CachedQuestionGenerator", "Services", "build_services", "MissingPart", "PartUnavailable",
]
