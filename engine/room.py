"""State machine room. Tanpa import streamlit."""
from __future__ import annotations

import random
import secrets
import time
import uuid
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from core import config
from core.contracts import Question, RoomSpec, ValidationError


class Phase(str, Enum):
    LOBBY = "lobby"
    BRIEF = "brief"
    QUESTION = "question"
    ANSWER = "answer"
    REVEAL = "reveal"
    SCORE = "score"
    FINAL = "final"

    @property
    def label(self) -> str:
        return {
            "lobby": "Lobby", "brief": "Aturan main", "question": "Soal",
            "answer": "Menjawab", "reveal": "Pembahasan", "score": "Skor",
            "final": "Selesai",
        }[self.value]


@dataclass
class Player:
    id: str
    name: str
    score: int = 0
    alive: bool = True
    team: int | None = None
    connected: bool = True
    correct_rounds: int = 0

    @property
    def team_name(self) -> str:
        if self.team is None:
            return ""
        return config.KUBU_TEAM_NAMES[self.team % len(config.KUBU_TEAM_NAMES)]


@dataclass
class RoundResult:
    round_no: int
    question: Question
    counts: list[int]
    deltas: dict[str, int]
    eliminated: list[str] = field(default_factory=list)
    note: str = ""
    # Pilihan yang ditandai ✅ saat pembahasan. None = answer_index soal.
    # Satu Frekuensi memakai pilihan mayoritas karena tidak ada jawaban benar.
    reveal_index: int | None = None
    # Rincian pembahasan untuk game tanpa pilihan ganda (tebakan, voting, log kartu).
    lines: tuple[str, ...] = ()

    @property
    def correct_count(self) -> int:
        return self.counts[self.highlight_index] if self.counts else 0

    @property
    def highlight_index(self) -> int:
        return self.question.answer_index if self.reveal_index is None else self.reveal_index


@dataclass(frozen=True)
class Panel:
    """Tampilan HP satu peserta untuk game yang inputnya bukan pilihan ganda.

    kind: text | slider | vote | direction | actions | wait.
    options: pasangan (nilai, label) untuk vote/direction/actions.
    arg: dikirim balik bersama aksi (mis. nomor kartu Tabu) supaya ketukan ganda tidak dobel.
    """

    kind: str
    title: str = ""
    lines: tuple[str, ...] = ()
    options: tuple[tuple[str, str], ...] = ()
    done: bool = False
    value: Any = None
    arg: int | None = None


@dataclass(frozen=True)
class Board:
    """Tampilan host (layar laptop) untuk game yang inputnya bukan pilihan ganda."""

    title: str = ""
    lines: tuple[str, ...] = ()
    # Aksi host yang tersedia sekarang: (aksi, label). Aksi "merge" memakai merge_options.
    actions: tuple[tuple[str, str], ...] = ()
    merge_options: tuple[tuple[str, str], ...] = ()


INPUT_KINDS = ("text", "slider", "vote", "direction")


class Room:
    """Satu sesi permainan. Semua transisi fase lewat version (compare-and-set)."""

    def __init__(self, code: str, host_token: str, spec: RoomSpec, now: float, rng_seed: int | None = None):
        self.code = code
        self.host_token = host_token
        self.spec = spec
        self.created_at = now
        self.last_activity = now
        self.started_at: float | None = None
        self.phase = Phase.LOBBY
        self.round_no = 0
        self.version = 0
        self.deadline: float | None = None
        # Jeda host: sisa detik timer saat dijeda + kapan mulai dijeda.
        self.paused_left: float | None = None
        self.paused_at: float | None = None
        self.players: dict[str, Player] = {}
        self.answers: dict[str, int] = {}
        self.answer_times: dict[str, float] = {}
        # Input non-pilihan-ganda (teks, slider, voting) untuk langkah berjalan.
        self.inputs: dict[str, Any] = {}
        # Langkah di dalam fase ANSWER (mis. Gelombang Pikiran: clue -> tebak -> curi).
        self.step = ""
        self.step_seconds = spec.seconds_per_round
        # Pesan rahasia per peserta untuk ronde berjalan (peran pemandu/penyusup).
        self.notes: dict[str, str] = {}
        self.results: list[RoundResult] = []
        self.team_totals: dict[int, float] = {}
        self.rng = random.Random(rng_seed if rng_seed is not None else secrets.randbits(32))
        from engine.mechanics import build_mechanic

        self.mechanic = build_mechanic(spec.game.mechanic)
        self.mechanic.setup(self)

    # ------------------------------------------------------------- helpers
    @property
    def total_rounds(self) -> int:
        return self.mechanic.total_rounds(self)

    @property
    def game_title(self) -> str:
        return self.spec.title or self.spec.game.title

    def question(self) -> Question:
        return self.mechanic.question(self)

    def alive_players(self) -> list[Player]:
        return [p for p in self.players.values() if p.alive]

    @property
    def paused(self) -> bool:
        return self.paused_left is not None

    def seconds_left(self, now: float) -> int:
        if self.paused_left is not None:
            return max(0, int(round(self.paused_left)))
        if self.deadline is None:
            return 0
        return max(0, int(round(self.deadline - now)))

    def is_host(self, token: str) -> bool:
        return bool(token) and secrets.compare_digest(token, self.host_token)

    def _touch(self, now: float) -> None:
        self.last_activity = now

    def _unpause(self) -> None:
        self.paused_left = None
        self.paused_at = None

    def _go(self, phase: Phase, now: float, seconds: float | None) -> None:
        self._unpause()
        self.phase = phase
        self.deadline = None if seconds is None else now + seconds
        self.version += 1
        self._touch(now)

    # -------------------------------------------------------------- joining
    def join(self, name: str, now: float) -> Player:
        name = (name or "").strip()[: config.MAX_NAME_LENGTH]
        if not name:
            raise ValidationError("Nama tidak boleh kosong.")
        if self.phase is not Phase.LOBBY:
            raise ValidationError("Game sudah berjalan, tidak bisa ikut sekarang.")
        if len(self.players) >= min(self.spec.max_players, config.MAX_PLAYERS):
            raise ValidationError("Room sudah penuh.")
        if any(p.name.lower() == name.lower() for p in self.players.values()):
            raise ValidationError("Nama itu sudah dipakai. Pilih nama lain.")
        player = Player(id=uuid.uuid4().hex[:12], name=name)
        self.players[player.id] = player
        self._touch(now)
        return player

    # ------------------------------------------------------------ lifecycle
    def start(self, now: float, expected_version: int | None = None) -> None:
        self._check_version(expected_version)
        if self.phase is not Phase.LOBBY:
            raise ValidationError("Game sudah dimulai.")
        needed = max(config.MIN_PLAYERS, getattr(self.mechanic, "min_players", config.MIN_PLAYERS))
        if len(self.players) < needed:
            raise ValidationError(
                f"Mekanik {self.mechanic.label} butuh minimal {needed} peserta untuk mulai "
                f"(sekarang {len(self.players)})."
            )
        self.started_at = now
        self.mechanic.setup(self, start=True)
        self._begin_round(1, now)
        self._go(Phase.BRIEF, now, config.BRIEF_SECONDS)

    def _begin_round(self, round_no: int, now: float) -> None:
        self.round_no = round_no
        self.answers = {}
        self.answer_times = {}
        self.notes = {}
        self.inputs = {}
        self.mechanic.prepare_round(self)
        self.step = self.mechanic.first_step(self)
        self.deadline = now + config.QUESTION_READ_SECONDS

    def _check_version(self, expected_version: int | None) -> None:
        if expected_version is not None and expected_version != self.version:
            raise ValidationError("State room sudah berubah, muat ulang halaman.")

    # -------------------------------------------------------------- answers
    def can_submit(self, player_id: str, now: float) -> bool:
        if self.phase is not Phase.ANSWER or self.paused:
            return False
        if self.deadline is not None and now > self.deadline + 2:  # toleransi jaringan
            return False
        player = self.players.get(player_id)
        if player is None or not player.alive:
            return False
        if player_id in self.answers:
            return False
        return self.mechanic.can_submit(self, player)

    def submit(self, player_id: str, option_index: int, now: float) -> None:
        if not self.can_submit(player_id, now):
            raise ValidationError("Jawaban tidak bisa dikirim sekarang.")
        q = self.question()
        if not 0 <= option_index < len(q.options):
            raise ValidationError("Pilihan tidak valid.")
        self.answers[player_id] = option_index
        self.answer_times[player_id] = now
        self._touch(now)
        eligible = [p for p in self.alive_players() if self.mechanic.can_submit(self, p)]
        if eligible and all(p.id in self.answers for p in eligible):
            self._advance_from_answer(now)

    # ------------------------------------------------------------ advancing
    def advance(self, now: float, expected_version: int | None = None) -> None:
        """Pindah satu fase, boleh sebelum deadline (dipakai host)."""
        self._check_version(expected_version)
        self._step(now, forced=True)

    def tick(self, now: float) -> bool:
        """Maju otomatis selama deadline lewat. True bila fase berubah."""
        if self.paused:
            return False
        changed = False
        guard = 0
        while guard < 200:
            guard += 1
            if self.phase in (Phase.LOBBY, Phase.FINAL):
                break
            if self.deadline is None or now < self.deadline:
                break
            self._step(now, forced=False)
            changed = True
        if (self.phase is not Phase.FINAL and self.started_at is not None
                and now - self.started_at > config.MAX_SESSION_SECONDS):
            self._go(Phase.FINAL, now, None)
            changed = True
        return changed

    def _step(self, now: float, forced: bool) -> None:
        if self.phase is Phase.LOBBY:
            self.start(now)
        elif self.phase is Phase.BRIEF:
            self._go(Phase.QUESTION, now, config.QUESTION_READ_SECONDS)
        elif self.phase is Phase.QUESTION:
            self.step_seconds = self.mechanic.answer_seconds(self)
            self._go(Phase.ANSWER, now, self.step_seconds)
        elif self.phase is Phase.ANSWER:
            self._finish_step(now)
        elif self.phase is Phase.REVEAL:
            self._go(Phase.SCORE, now, config.SCORE_SECONDS)
        elif self.phase is Phase.SCORE:
            if self.round_no >= self.total_rounds or self.mechanic.is_finished(self):
                self._go(Phase.FINAL, now, None)
            else:
                self._begin_round(self.round_no + 1, now)
                self._go(Phase.QUESTION, now, config.QUESTION_READ_SECONDS)
        else:
            return
        if forced:
            self._touch(now)

    # ------------------------------------------------ input non-pilihan-ganda
    def can_input(self, player_id: str, now: float) -> bool:
        if self.phase is not Phase.ANSWER or self.paused:
            return False
        if self.deadline is not None and now > self.deadline + 2:
            return False
        player = self.players.get(player_id)
        if player is None or not player.alive:
            return False
        if self.mechanic.input_kind(self, player) not in INPUT_KINDS:
            return False
        return player_id not in self.inputs or self.mechanic.allow_change(self)

    def send_input(self, player_id: str, value: Any, now: float) -> None:
        """Kirim jawaban teks / nilai slider / pilihan voting untuk langkah berjalan."""
        if not self.can_input(player_id, now):
            raise ValidationError("Input tidak bisa dikirim sekarang.")
        player = self.players[player_id]
        self.inputs[player_id] = self.mechanic.accept(self, player, value)
        self.answer_times[player_id] = now
        self._touch(now)
        if self.mechanic.step_done(self):
            self._finish_step(now)

    def act(self, player_id: str, action: str, now: float, arg: int | None = None) -> None:
        """Aksi instan peserta (Tabu Kilat: BENER / SKIP / BUZZ)."""
        if self.phase is not Phase.ANSWER:
            raise ValidationError("Aksi tidak bisa dilakukan sekarang.")
        if self.paused:
            raise ValidationError("Game lagi dijeda host.")
        player = self.players.get(player_id)
        if player is None:
            raise ValidationError("Peserta tidak ditemukan.")
        self.mechanic.act(self, player, action, now, arg)
        self._touch(now)

    def host_act(self, action: str, payload: Any, now: float,
                 expected_version: int | None = None) -> None:
        """Aksi host khusus game (gabung jawaban Satu Frekuensi, vonis tebakan Mr. White)."""
        self._check_version(expected_version)
        if self.phase is not Phase.ANSWER:
            raise ValidationError("Aksi host tidak tersedia di fase ini.")
        if self.mechanic.host_act(self, action, payload, now):
            self._finish_step(now)
        self._touch(now)

    def _finish_step(self, now: float) -> None:
        """Akhiri langkah berjalan: lanjut ke langkah berikutnya atau ke pembahasan."""
        nxt = self.mechanic.next_step(self, now)
        if nxt is None:
            self._advance_from_answer(now)
            return
        self.step, seconds = nxt
        self._unpause()
        self.inputs = {}
        self.answer_times = {}
        self.step_seconds = seconds
        self.deadline = now + seconds
        self.version += 1
        self._touch(now)

    def _advance_from_answer(self, now: float) -> None:
        result = self.mechanic.score_round(self)
        self.results.append(result)
        self._go(Phase.REVEAL, now, config.REVEAL_SECONDS)

    # ------------------------------------------------------ kontrol waktu host
    def pause(self, now: float, expected_version: int | None = None) -> None:
        """Bekukan timer fase berjalan. Peserta tidak bisa menjawab selama dijeda."""
        self._check_version(expected_version)
        if self.phase in (Phase.LOBBY, Phase.FINAL) or self.deadline is None:
            raise ValidationError("Tidak ada timer yang bisa dijeda sekarang.")
        if self.paused:
            raise ValidationError("Game sudah dijeda.")
        self.paused_left = max(0.0, self.deadline - now)
        self.paused_at = now
        self.version += 1
        self._touch(now)

    def resume(self, now: float, expected_version: int | None = None) -> None:
        """Lanjutkan timer dari sisa detik saat dijeda."""
        self._check_version(expected_version)
        if not self.paused:
            raise ValidationError("Game tidak sedang dijeda.")
        gap = max(0.0, now - (self.paused_at or now))
        self.deadline = now + max(1.0, self.paused_left or 0.0)
        # Waktu jeda tidak dihitung: geser waktu jawab (poin kecepatan Kuis) dan batas sesi.
        self.answer_times = {pid: t + gap for pid, t in self.answer_times.items()}
        if self.started_at is not None:
            self.started_at += gap
        self._unpause()
        self.version += 1
        self._touch(now)

    def add_time(self, seconds: int, now: float, expected_version: int | None = None) -> None:
        """Tambah (positif) atau kurangi (negatif) sisa waktu fase berjalan."""
        self._check_version(expected_version)
        if self.phase in (Phase.LOBBY, Phase.FINAL) or self.deadline is None:
            raise ValidationError("Tidak ada timer yang bisa diubah sekarang.")
        seconds = int(seconds)
        if not -config.MAX_SECONDS_PER_ROUND <= seconds <= config.MAX_SECONDS_PER_ROUND or seconds == 0:
            raise ValidationError("Perubahan waktu tidak valid.")
        if self.paused:
            self.paused_left = max(1.0, (self.paused_left or 0.0) + seconds)
        else:
            self.deadline = max(now + 1, self.deadline + seconds)
        if self.phase is Phase.ANSWER:
            self.step_seconds = max(1, self.step_seconds + seconds)
        self.version += 1
        self._touch(now)

    def set_round_seconds(self, seconds: int, now: float, expected_version: int | None = None) -> None:
        """Ubah durasi jawab per ronde untuk langkah/ronde berikutnya."""
        self._check_version(expected_version)
        if self.phase is Phase.FINAL:
            raise ValidationError("Game sudah selesai.")
        seconds = config.clamp(int(seconds), config.MIN_SECONDS_PER_ROUND, config.MAX_SECONDS_PER_ROUND)
        self.spec = replace(self.spec, seconds_per_round=seconds)
        self.version += 1
        self._touch(now)

    def end(self, now: float, expected_version: int | None = None) -> None:
        self._check_version(expected_version)
        self._go(Phase.FINAL, now, None)

    # ------------------------------------------------------------- reading
    def leaderboard(self) -> list[Player]:
        return sorted(self.players.values(), key=lambda p: (-p.score, p.name.lower()))

    def team_leaderboard(self) -> list[tuple[str, float]]:
        return sorted(
            ((config.KUBU_TEAM_NAMES[t], round(v, 1)) for t, v in self.team_totals.items()),
            key=lambda x: -x[1],
        )

    def answered_count(self) -> int:
        return len(self.answers)

    def counts(self, question: Question) -> list[int]:
        counts = [0] * len(question.options)
        for idx in self.answers.values():
            if 0 <= idx < len(counts):
                counts[idx] += 1
        return counts


def now_epoch() -> float:
    return time.time()
