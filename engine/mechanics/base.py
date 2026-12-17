"""Kontrak mekanik: prepare_round / submit / score / eliminate.

Setiap mekanik engine mengimplementasikan kelas ini. Engine room memanggil:
- setup(room)              saat room dibuat / game dimulai (undian kubu, dll)
- prepare_round(room)      awal tiap ronde (pilih penyusup, reset)
- can_submit(room,player)  boleh tidak peserta mengirim jawaban
- score_round(room)        hitung poin ronde ini -> RoundResult
- is_finished(room)        game berhenti lebih awal (mis. tinggal 1 peserta)
"""
from __future__ import annotations

from engine.room import Player, Room, RoundResult


class BaseMechanic:
    name = "quiz"
    label = "Kuis"
    description = ""
    #: Aturan main mekanik ini. Milik engine (bagian Rhama), bukan katalog PM.
    rules: tuple[str, ...] = ()
    #: False bila mekanik ini belum dinamai Project Plan dan masih usulan.
    confirmed = True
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
               note: str = "", reveal_index: int | None = None) -> RoundResult:
        q = room.question()
        return RoundResult(
            round_no=room.round_no,
            question=q,
            counts=room.counts(q),
            deltas=deltas,
            eliminated=eliminated,
            saboteur_id=room.saboteur_id,
            note=note,
            reveal_index=reveal_index,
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
