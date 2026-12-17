"""Mekanik Tabu Kilat: satu pemandu menjelaskan kata rahasia tanpa kata terlarang.

Format soal: options = kata rahasia + kata pengecoh, answer_index = kata rahasia,
secret = daftar kata terlarang. Pemandu bergilir antar kubu; dia melihat kata
rahasia dan kata terlarang di HP, lalu menjelaskan secara lisan. Peserta lain
menebak di HP. Kubu pemandu 100 poin bila benar, kubu lawan 50 poin (curi).
Pemandu dapat 20 poin per kawan sekubu yang benar (maks 150).
"""
from __future__ import annotations

from core import config
from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult

STEAL_POINTS = 50


class TabuMechanic(BaseMechanic):
    name = "tabu"
    label = "Tabu Kilat"
    description = "Pemandu menjelaskan kata rahasia tanpa kata terlarang; kubu menebak di HP."
    min_players = 4
    hint = "Dengarkan pemandu, tebak kata rahasianya."
    rules = (
        "Peserta dibagi ke dua kubu saat game dimulai.",
        "Tiap ronde satu pemandu bergiliran dari kubu yang berbeda.",
        "Pemandu melihat kata rahasia dan kata terlarang, lalu menjelaskan secara lisan.",
        "Pemandu dilarang menyebut kata rahasia dan kata terlarang; host boleh membatalkan ronde.",
        "Kubu pemandu 100 poin bila benar, kubu lawan 50 poin bila benar (curi).",
        "Pemandu dapat 20 poin per kawan sekubu yang benar, kubu dengan rata-rata tertinggi menang.",
    )

    def __init__(self) -> None:
        self.guide_id: str | None = None

    def setup(self, room: Room, start: bool = False) -> None:
        if start:
            roles.assign_teams(room)

    def prepare_round(self, room: Room) -> None:
        guide = roles.rotate_guide(room)
        self.guide_id = guide.id if guide else None
        if guide is None:
            return
        q = room.question()
        taboo = q.secret or "-"
        room.notes[guide.id] = (
            f"🎤 Kamu PEMANDU ronde ini ({guide.team_name}). Kata rahasia: **{q.answer}**. "
            f"Jelaskan secara lisan tanpa menyebut kata itu dan kata terlarang: {taboo}."
        )

    def can_submit(self, room: Room, player: Player) -> bool:
        return player.id != self.guide_id

    def score_round(self, room: Room) -> RoundResult:
        guide = room.players.get(self.guide_id or "")
        correct = self.correct_players(room)
        deltas: dict[str, int] = {}
        teammates_hit = 0
        for p in correct:
            if p.id == self.guide_id:
                continue
            same_team = guide is not None and p.team == guide.team
            deltas[p.id] = config.POINTS_CORRECT if same_team else STEAL_POINTS
            teammates_hit += int(same_team)
        if guide is not None and teammates_hit:
            deltas[guide.id] = min(config.GUIDE_MAX_POINTS,
                                   config.GUIDE_POINTS_PER_HIT * teammates_hit)
        self.apply(room, deltas)
        roles.add_team_average(room, deltas)
        note = (f"Pemandu: {guide.name} ({guide.team_name}), {teammates_hit} kawan sekubu benar."
                if guide else "")
        return self.result(room, deltas, [], note)
