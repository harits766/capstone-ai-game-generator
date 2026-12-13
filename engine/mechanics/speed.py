"""Mekanik ronde cepat (ASUMSI): poin makin besar bila menjawab makin cepat."""
from __future__ import annotations

from core import config
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult


class SpeedMechanic(BaseMechanic):
    name = "speed"
    label = "Ronde Cepat"
    description = "Jawaban benar 50 poin + bonus kecepatan sampai 50 poin."
    confirmed = False  # tidak dinamai Project Plan, masih usulan App Developer
    hint = "Makin cepat, makin besar poinnya."
    rules = (
        "Soal muncul serentak di semua HP.",
        "Jawaban benar mendapat 50 poin ditambah bonus kecepatan.",
        "Penjawab benar pertama mendapat bonus 25 poin.",
        "Jawaban salah tidak mendapat poin.",
    )

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        correct = self.correct_players(room)
        correct.sort(key=lambda p: room.answer_times.get(p.id, float("inf")))
        deadline = room.deadline or 0.0
        window = max(1, room.spec.seconds_per_round)
        deltas: dict[str, int] = {}
        for rank, player in enumerate(correct):
            answered_at = room.answer_times.get(player.id, deadline)
            left = max(0.0, min(1.0, (deadline - answered_at) / window))
            points = config.SPEED_BASE_POINTS + round(config.SPEED_MAX_BONUS * left)
            if rank == 0:
                points += config.SPEED_FIRST_BONUS
            deltas[player.id] = points
        self.apply(room, deltas)
        fastest = correct[0].name if correct else ""
        note = f"Jawaban benar tercepat: {fastest}." if fastest else ""
        return self.result(room, deltas, [], note)
