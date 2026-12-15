"""Bagian tim lain yang belum ada: status jujur, bukan data tiruan.

Aplikasi App Developer (Rhama) tidak boleh mengarang hasil kerja peran lain.
Setiap kemampuan milik peran lain diwakili satu adapter kosong di sini:
interface-nya jelas, implementasi default-nya menolak dengan keterangan
siapa pemiliknya, file apa yang harus dibuat, dan apa bentuk datanya.

Daftar di MISSING_PARTS adalah satu-satunya sumber kebenaran untuk teks
status di UI dan untuk MISSING.md. Modul ini tidak boleh import streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.contracts import AgentReply, EventProfile, GameCard, Question


@dataclass(frozen=True)
class MissingPart:
    """Satu kemampuan milik peran lain yang belum tersedia."""

    key: str  # nama slot adapter, mis. "ranker"
    title: str  # nama yang dipakai di UI
    owner: str  # siapa yang mengerjakan
    role: str  # peran di Project Plan
    paths: tuple[str, ...]  # file/folder yang harus ada
    expects: str  # bentuk data yang app harapkan
    adapter: str  # tempat menyambungkannya
    blocks: tuple[str, ...] = ()  # halaman/fitur yang ikut tertahan
    next_step: str = ""  # langkah yang harus dilakukan pemilik bagian

    @property
    def paths_text(self) -> str:
        return ", ".join(self.paths)

    def status_line(self) -> str:
        return f"{self.title} belum tersedia: menunggu {self.paths_text} dari {self.owner}."


class PartUnavailable(RuntimeError):
    """Dipakai saat app memanggil kemampuan yang belum ada.

    UI menangkap error ini dan menampilkan kartu status, bukan traceback.
    """

    def __init__(self, missing: MissingPart):
        super().__init__(missing.status_line())
        self.missing = missing


_AISYAH = ("Aisyah", "GenAI Engineer")
_RAJA = ("Raja Rafli", "ML Engineer")
_HARITS = ("Harits", "Data Engineer")
_OKTA = ("Okta", "PM & QA")

MISSING_PARTS: dict[str, MissingPart] = {
    "agent": MissingPart(
        key="agent",
        title="Agent Game Master",
        owner=_AISYAH[0],
        role=_AISYAH[1],
        paths=("core/llm/", "agent/"),
        expects=(
            "Objek dengan reply(message, history, document_text, profile) -> AgentReply. "
            "AgentReply berisi text, games (list GameCard), room_spec (RoomSpec atau None), "
            "tool_calls (list nama tool)."
        ),
        adapter="core.adapters.GameMasterAgent -> build_overrides()['agent']",
        blocks=("Halaman Chat",),
        next_step=(
            "Buat agent LangChain Game Master + 7 tools, lalu daftarkan di integrations.py."
        ),
    ),
    "questions": MissingPart(
        key="questions",
        title="Chain pembuat soal",
        owner=_AISYAH[0],
        role=_AISYAH[1],
        paths=("generator/",),
        expects=(
            "Objek dengan generate(text, n, topic) -> list[Question]. Question berisi prompt, "
            "options (2-6 pilihan), answer_index, explanation, source (potongan dokumen asal)."
        ),
        adapter="core.adapters.QuestionGenerator -> build_overrides()['questions']",
        blocks=("Soal otomatis dari dokumen di halaman Buat Manual",),
        next_step=(
            "Buat chain retrieval + output terstruktur yang mengembalikan list[Question]."
        ),
    ),
    "reader": MissingPart(
        key="reader",
        title="Parser dokumen PDF/DOCX/TXT",
        owner=_AISYAH[0],
        role=_AISYAH[1],
        paths=("core/llm/document.py",),
        expects="Objek dengan read(data: bytes, filename: str) -> str (teks polos).",
        adapter="core.adapters.DocumentReader -> build_overrides()['reader']",
        blocks=("Unggah dokumen materi",),
        next_step="Buat parser PDF/DOCX/TXT yang mengembalikan teks polos.",
    ),
    "designer": MissingPart(
        key="designer",
        title="Chain desainer game custom",
        owner=_AISYAH[0],
        role=_AISYAH[1],
        paths=("generator/custom_game.py",),
        expects=(
            "Objek dengan design(idea: str) -> GameCard (is_custom=True, 4-7 aturan, "
            "mekanik salah satu dari 5 mekanik engine)."
        ),
        adapter="core.adapters.CustomGameDesigner -> build_overrides()['designer']",
        blocks=("Rancang otomatis di halaman Game Custom",),
        next_step=(
            "Buat chain yang mengubah ide bebas menjadi GameCard dan lolos aturan kunci."
        ),
    ),
    "ranker": MissingPart(
        key="ranker",
        title="Ranking library (5 game) dan metrik model",
        owner=_RAJA[0],
        role=_RAJA[1],
        paths=("models/",),
        expects=(
            "Objek dengan top_games(profile, n) -> list[GameCard] (score 0..1, trend_delta) dan "
            "model_report() -> dict berisi metrik model tren (MAE, akurasi arah, Precision@10) "
            "dan model daya tarik (ROC-AUC)."
        ),
        adapter="core.adapters.GameRanker -> build_overrides()['ranker']",
        blocks=("Skor ranking di halaman Tren", "Halaman Model"),
        next_step=(
            "Latih model tren dan model daya tarik, simpan di models/, lalu ekspos skor library."
        ),
    ),
    "trends": MissingPart(
        key="trends",
        title="Data tren minat game",
        owner=_HARITS[0],
        role=_HARITS[1],
        paths=("data/real/",),
        expects=(
            "Objek dengan weekly_series() -> dict[judul game, list[(tanggal ISO minggu, nilai)]] "
            "dari Wikipedia Pageviews + Google Trends Indonesia."
        ),
        adapter="core.adapters.TrendSource -> build_overrides()['trends']",
        blocks=("Grafik di halaman Tren",),
        next_step=(
            "Jalankan script penarik data, simpan hasil di data/real/, lalu ekspos deret mingguan."
        ),
    ),
    "catalog": MissingPart(
        key="catalog",
        title="Katalog game",
        owner=_OKTA[0],
        role=_OKTA[1],
        paths=("docs/catalog.md",),
        expects=(
            "Objek dengan games() -> list[GameCard]: game_id, title, mechanic (salah satu dari 5 "
            "mekanik engine), description, rules, tags jenis acara."
        ),
        adapter="core.adapters.GameCatalog -> build_overrides()['catalog']",
        blocks=("Pilihan game di halaman Buat Manual", "Halaman Tren"),
        next_step=(
            "Tulis Katalog game beserta mekanik dan tag jenis acara, lalu ekspos ke adapter."
        ),
    ),
}

#: Slot adapter yang dipakai core.adapters.build_services().
ADAPTER_KEYS: tuple[str, ...] = (
    "agent", "questions", "reader", "designer", "ranker", "trends", "catalog",
)

#: Kekurangan yang tidak dipanggil app, tetap dicatat di MISSING.md.
DOC_ONLY_PARTS: tuple[MissingPart, ...] = (
    MissingPart(
        key="ground_truth",
        title="Dokumen ground truth mingguan",
        owner=_OKTA[0],
        role=_OKTA[1],
        paths=("docs/GROUND_TRUTH.md",),
        expects="Catatan mingguan apakah ranking library STABIL atau BERUBAH.",
        adapter="(tidak dipanggil app)",
        blocks=(),
        next_step="Tulis catatan mingguan setelah data Senin masuk.",
    ),
)


def missing(key: str) -> MissingPart:
    return MISSING_PARTS[key]


# ------------------------------------------------------------ adapter kosong
class _Pending:
    """Induk adapter kosong: setiap panggilan menolak dengan keterangan."""

    key = ""

    @property
    def missing(self) -> MissingPart:
        return MISSING_PARTS[self.key]

    def _fail(self) -> PartUnavailable:
        return PartUnavailable(self.missing)


class PendingAgent(_Pending):
    key = "agent"

    def reply(self, message: str, history: list[dict[str, str]], document_text: str = "",
              profile: EventProfile | None = None) -> AgentReply:
        raise self._fail()


class PendingQuestionGenerator(_Pending):
    key = "questions"

    def generate(self, text: str, n: int, topic: str = "") -> list[Question]:
        raise self._fail()


class PendingDocumentReader(_Pending):
    key = "reader"

    def read(self, data: bytes, filename: str) -> str:
        raise self._fail()


class PendingDesigner(_Pending):
    key = "designer"

    def design(self, idea: str) -> GameCard:
        raise self._fail()


class PendingRanker(_Pending):
    key = "ranker"

    def top_games(self, profile: EventProfile | None = None, n: int = 10) -> list[GameCard]:
        raise self._fail()

    def model_report(self) -> dict[str, Any]:
        raise self._fail()


class PendingTrendSource(_Pending):
    key = "trends"

    def weekly_series(self) -> dict[str, list[tuple[str, float]]]:
        raise self._fail()


class PendingCatalog(_Pending):
    key = "catalog"

    def games(self) -> list[GameCard]:
        raise self._fail()


PENDING_IMPLEMENTATIONS: dict[str, Any] = {
    "agent": PendingAgent,
    "questions": PendingQuestionGenerator,
    "reader": PendingDocumentReader,
    "designer": PendingDesigner,
    "ranker": PendingRanker,
    "trends": PendingTrendSource,
    "catalog": PendingCatalog,
}
