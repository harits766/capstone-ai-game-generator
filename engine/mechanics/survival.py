"""Mekanik survival: salah atau tidak menjawab = gugur."""
from __future__ import annotations

from core import config
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult


class SurvivalMechanic(BaseMechanic):
    name = "survival"
    label = "Survival"
    description = "Salah sekali gugur. Bertahan sampai peserta terakhir."
    confirmed = True
    hint = "Salah sekali = gugur. Hati-hati."
    rules = (
        "Semua peserta mulai dalam keadaan hidup.",
        "Jawaban salah atau tidak menjawab berarti gugur.",
        "Jika semua yang tersisa salah, tidak ada yang gugur di ronde itu.",
        "Peserta terakhir yang bertahan menang.",
    )

    def is_finished(self, room: Room) -> bool:
        return len(room.alive_players()) <= 1

    def score_round(self, room: Room) -> RoundResult:
        alive = room.alive_players()
        correct = self.correct_players(room)
        deltas = {p.id: config.POINTS_SURVIVE for p in correct}
        self.apply(room, deltas)
        wrong = [p for p in alive if p not in correct]
        eliminated: list[str] = []
        note = ""
        if not correct:
            note = "Semua yang tersisa salah, jadi tidak ada yang gugur di ronde ini."
        elif wrong:
            for p in wrong:
                p.alive = False
                eliminated.append(p.name)
        return self.result(room, deltas, eliminated, note)
