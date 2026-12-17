"""Kontrak data bersama antara App, GenAI, dan ML.

Bagian GenAI (agent, chain soal, desainer game) dan ML (ranking library)
mengembalikan objek dari modul ini. Tidak boleh import streamlit.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from core import config


class ValidationError(ValueError):
    """Input melanggar batas sistem atau aturan kunci."""


@dataclass(frozen=True)
class Question:
    """Satu soal pilihan ganda. answer_index menunjuk ke options."""

    prompt: str
    options: tuple[str, ...]
    answer_index: int
    explanation: str = ""
    source: str = ""  # potongan dokumen asal soal, untuk audit "tidak mengarang"
    # Info rahasia untuk peran khusus ronde ini (mis. kata terlarang Tabu Kilat,
    # kata warga Undercover). Hanya ditampilkan ke peserta yang diberi peran.
    secret: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", tuple(self.options))
        if not self.prompt.strip():
            raise ValidationError("Soal tidak boleh kosong.")
        if not 2 <= len(self.options) <= 6:
            raise ValidationError("Soal harus punya 2 sampai 6 pilihan.")
        if len(set(self.options)) != len(self.options):
            raise ValidationError("Pilihan jawaban tidak boleh kembar.")
        if not 0 <= self.answer_index < len(self.options):
            raise ValidationError("answer_index di luar jangkauan pilihan.")

    @property
    def answer(self) -> str:
        return self.options[self.answer_index]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["options"] = list(self.options)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Question":
        return cls(
            prompt=d["prompt"],
            options=tuple(d["options"]),
            answer_index=int(d["answer_index"]),
            explanation=d.get("explanation", ""),
            source=d.get("source", ""),
            secret=d.get("secret", ""),
        )


@dataclass(frozen=True)
class GameCard:
    """Satu game di library 5 game atau slot game custom."""

    game_id: str
    title: str
    mechanic: str
    description: str
    rules: tuple[str, ...]
    roles: tuple[str, ...] = config.CUSTOM_GAME_REQUIRED_ROLES
    score: float = 0.0  # skor ranking dari ML (0..1)
    trend_delta: float = 0.0  # perubahan minat minggu ini (dari ML/data)
    is_custom: bool = False
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "rules", tuple(self.rules))
        object.__setattr__(self, "roles", tuple(self.roles))
        object.__setattr__(self, "tags", tuple(self.tags))
        if self.mechanic not in config.ALL_MECHANICS:
            raise ValidationError(
                f"Mekanik '{self.mechanic}' bukan salah satu dari {config.ALL_MECHANICS}."
            )


def validate_custom_game(card: GameCard) -> list[str]:
    """Aturan kunci game custom. Mengembalikan daftar pelanggaran (kosong = lolos)."""
    problems: list[str] = []
    n = len([r for r in card.rules if r.strip()])
    if not config.CUSTOM_GAME_MIN_RULES <= n <= config.CUSTOM_GAME_MAX_RULES:
        problems.append(
            f"Game custom wajib {config.CUSTOM_GAME_MIN_RULES} sampai "
            f"{config.CUSTOM_GAME_MAX_RULES} aturan (sekarang {n})."
        )
    roles = {r.strip().lower() for r in card.roles}
    for required in config.CUSTOM_GAME_REQUIRED_ROLES:
        if required not in roles:
            problems.append(f"Game custom wajib punya peran '{required}'.")
    if card.mechanic not in config.ALL_MECHANICS:
        problems.append("Game dasar harus salah satu mekanik engine (5 game library atau quiz/survival/kubu).")
    if not card.title.strip():
        problems.append("Judul game tidak boleh kosong.")
    elif len(card.title.strip()) > config.CUSTOM_GAME_MAX_TITLE_CHARS:
        problems.append(f"Judul game maksimal {config.CUSTOM_GAME_MAX_TITLE_CHARS} karakter.")
    # Guardrail versi solo (core/rules.py): aturan pendek, tanpa kode/link.
    long = [i + 1 for i, r in enumerate(card.rules) if len(r.strip()) > config.CUSTOM_GAME_MAX_RULE_CHARS]
    if long:
        problems.append(f"Aturan nomor {long} terlalu panjang (maks {config.CUSTOM_GAME_MAX_RULE_CHARS} karakter).")
    if any(_UNSAFE_RULE.search(r) for r in (*card.rules, card.title, card.description)):
        problems.append("Aturan tidak boleh berisi kode atau link.")
    return problems


_UNSAFE_RULE = re.compile(r"<script|https?://|```|<iframe|javascript:", re.I)


@dataclass(frozen=True)
class RoomSpec:
    """Spesifikasi sesi yang siap dibuka menjadi room."""

    game: GameCard
    questions: tuple[Question, ...]
    seconds_per_round: int
    max_players: int = config.MAX_PLAYERS
    title: str = ""
    event_profile: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "questions", tuple(self.questions))

    @property
    def rounds(self) -> int:
        return len(self.questions)

    def validate(self) -> None:
        c = config
        if not c.MIN_ROUNDS <= self.rounds <= c.MAX_ROUNDS:
            raise ValidationError(
                f"Jumlah ronde harus {c.MIN_ROUNDS} sampai {c.MAX_ROUNDS} (sekarang {self.rounds})."
            )
        if not c.MIN_SECONDS_PER_ROUND <= self.seconds_per_round <= c.MAX_SECONDS_PER_ROUND:
            raise ValidationError(
                f"Waktu per ronde harus {c.MIN_SECONDS_PER_ROUND} sampai "
                f"{c.MAX_SECONDS_PER_ROUND} detik."
            )
        if not c.MIN_PLAYERS <= self.max_players <= c.MAX_PLAYERS:
            raise ValidationError(
                f"Kapasitas pemain harus {c.MIN_PLAYERS} sampai {c.MAX_PLAYERS}."
            )
        total = c.estimate_session_seconds(self.rounds, self.seconds_per_round)
        if total > c.MAX_SESSION_SECONDS:
            raise ValidationError(
                f"Perkiraan durasi {total // 60} menit melebihi batas 60 menit."
            )
        if self.game.mechanic not in c.ALL_MECHANICS:
            raise ValidationError("Mekanik tidak dikenal.")


@dataclass
class AgentReply:
    """Balasan agent Game Master untuk halaman chat.

    text: jawaban untuk ditampilkan.
    games: rekomendasi (dari tool recommend_games).
    room_spec: terisi bila agent sudah siap membuka room (tool create_room).
    tool_calls: nama tool yang dipanggil, untuk transparansi.
    offline: True bila dibuat planner offline tanpa LLM.
    """

    text: str
    games: list[GameCard] = field(default_factory=list)
    room_spec: RoomSpec | None = None
    tool_calls: list[str] = field(default_factory=list)
    offline: bool = True


@dataclass(frozen=True)
class EventProfile:
    """Profil acara dari host (input chat atau form)."""

    players: int = 10
    duration_minutes: int = 15
    event_type: str = "kelas"
    mode: str = "offline"  # online / offline
    location: str = ""
    topic: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
