"""Kontrak mekanik: prepare_round / submit / score / eliminate.

Setiap mekanik engine mengimplementasikan kelas ini. Engine room memanggil:
- setup(room)              saat room dibuat / game dimulai (undian kubu, dll)
- prepare_round(room)      awal tiap ronde (pilih penyusup, reset)
- can_submit(room,player)  boleh tidak peserta mengirim jawaban
- score_round(room)        hitung poin ronde ini -> RoundResult
- is_finished(room)        game berhenti lebih awal (mis. tinggal 1 peserta)

Game library versi Sigmagenk Arena (repo solo) memakai hook tambahan:
- question(room) / total_rounds(room)   kartu & jumlah giliran tidak harus 1 soal = 1 ronde
- first_step / next_step                langkah di dalam fase ANSWER (clue -> tebak -> curi)
- input_kind / accept / step_done       input teks, slider, voting, arah
- act / host_act                        tombol instan (BENER/SKIP/BUZZ) dan aksi host
- panel(room, player) / board(room)     tampilan HP peserta dan layar host
"""
from __future__ import annotations

from typing import Any

from core.contracts import Question, ValidationError
from engine.room import Board, Panel, Player, Room, RoundResult


class BaseMechanic:
    name = "quiz"
    label = "Kuis"
    description = ""
    #: Aturan main mekanik ini. Milik engine (bagian Rhama), bukan katalog PM.
    rules: tuple[str, ...] = ()
    #: True bila peserta menjawab dengan pilihan ganda (alur soal biasa).
    uses_choices = True
    #: True bila peserta dibagi ke dua kubu (papan skor kubu ditampilkan).
    has_teams = False
    #: Sebagian mekanik butuh peserta lebih banyak dari batas umum.
    min_players = 2
    #: Petunjuk singkat untuk peserta di HP.
    hint = ""

    # ------------------------------------------------------------------ hooks
    def setup(self, room: Room, start: bool = False) -> None:
        """Undian awal (mis. pembagian kubu). start=True saat game dimulai."""

    def prepare_round(self, room: Room) -> None:
        """Siapkan ronde baru."""

    def can_submit(self, room: Room, player: Player) -> bool:
        return True

    def is_finished(self, room: Room) -> bool:
        return False

    # ------------------------------------------- hook game non-pilihan-ganda
    def question(self, room: Room) -> Question:
        return room.spec.questions[room.round_no - 1]

    def total_rounds(self, room: Room) -> int:
        return room.spec.rounds

    def first_step(self, room: Room) -> str:
        return ""

    def answer_seconds(self, room: Room) -> int:
        return room.spec.seconds_per_round

    def next_step(self, room: Room, now: float) -> tuple[str, int] | None:
        """Langkah berikutnya di fase ANSWER, atau None untuk lanjut ke pembahasan."""
        return None

    def input_kind(self, room: Room, player: Player) -> str:
        return "choice" if self.can_submit(room, player) else "wait"

    def accept(self, room: Room, player: Player, value: Any) -> Any:
        raise ValidationError("Game ini tidak menerima input bebas.")

    def allow_change(self, room: Room) -> bool:
        return False

    def step_done(self, room: Room) -> bool:
        from engine.room import INPUT_KINDS

        waiting = [p for p in room.alive_players() if self.input_kind(room, p) in INPUT_KINDS]
        return bool(waiting) and all(p.id in room.inputs for p in waiting)

    def act(self, room: Room, player: Player, action: str, now: float, arg: int | None) -> None:
        raise ValidationError("Aksi tidak dikenal.")

    def host_act(self, room: Room, action: str, payload: Any, now: float) -> bool:
        """True bila langkah berjalan langsung diakhiri."""
        raise ValidationError("Aksi host tidak dikenal.")

    def panel(self, room: Room, player: Player) -> Panel | None:
        return None

    def board(self, room: Room) -> Board | None:
        return None

    # ------------------------------------------------------------------ util
    def correct_players(self, room: Room) -> list[Player]:
        q = room.question()
        return [p for p in room.alive_players() if room.answers.get(p.id) == q.answer_index]

    @staticmethod
    def apply(room: Room, deltas: dict[str, int]) -> list[str]:
        """Terapkan poin dan tandai ronde benar. Mengembalikan daftar yang gugur."""
        eliminated: list[str] = []
        q = room.question()
        for pid, delta in deltas.items():
            player = room.players.get(pid)
            if player is None:
                continue
            player.score += max(0, int(delta))
            if room.answers.get(pid) == q.answer_index:
                player.correct_rounds += 1
        return eliminated

    def result(self, room: Room, deltas: dict[str, int], eliminated: list[str],
               note: str = "", reveal_index: int | None = None,
               lines: tuple[str, ...] | list[str] = ()) -> RoundResult:
        q = room.question()
        return RoundResult(
            round_no=room.round_no,
            question=q,
            counts=room.counts(q),
            deltas=deltas,
            eliminated=eliminated,
            note=note,
            reveal_index=reveal_index,
            lines=tuple(lines),
        )

    # --------------------------------------------------------------- scoring
    def score_round(self, room: Room) -> RoundResult:
        correct = self.correct_players(room)
        deltas = {p.id: self._points_for(room, p) for p in correct}
        self.apply(room, deltas)
        return self.result(room, deltas, [])

    def _points_for(self, room: Room, player: Player) -> int:
        from core import config

        return config.POINTS_CORRECT
