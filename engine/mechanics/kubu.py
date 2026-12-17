"""Mekanik kubu: dua kubu, skor kubu dari persentase anggota yang benar."""
from __future__ import annotations

from core import config
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult


class KubuMechanic(BaseMechanic):
    name = "kubu"
    label = "Kubu"
    description = "Dua kubu. Skor kubu tiap ronde = persentase anggota yang menjawab benar."
    has_teams = True
    hint = "Bermain untuk kubu dan dirimu sendiri."
    rules = (
        "Peserta dibagi rata ke dua kubu saat game dimulai.",
        "Setiap peserta menjawab sendiri di HP.",
        "Skor kubu per ronde adalah persentase anggota yang menjawab benar.",
        "Kubu dengan skor total tertinggi menang.",
    )

    def setup(self, room: Room, start: bool = False) -> None:
        if not start:
            return
        order = list(room.players.values())
        room.rng.shuffle(order)
        for i, player in enumerate(order):
            player.team = i % len(config.KUBU_TEAM_NAMES)
        room.team_totals = {i: 0.0 for i in range(len(config.KUBU_TEAM_NAMES))}

    def score_round(self, room: Room) -> RoundResult:
        correct = self.correct_players(room)
        deltas = {p.id: config.POINTS_CORRECT for p in correct}
        self.apply(room, deltas)
        for team in range(len(config.KUBU_TEAM_NAMES)):
            members = [p for p in room.alive_players() if p.team == team]
            if not members:
                continue
            hit = sum(1 for p in members if p in correct)
            room.team_totals[team] = room.team_totals.get(team, 0.0) + 100.0 * hit / len(members)
        return self.result(room, deltas, [])
