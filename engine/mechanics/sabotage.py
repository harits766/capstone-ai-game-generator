"""Mekanik penyusup/sabotase (ASUMSI).

Satu peserta per ronde diam-diam menjadi penyusup: dia melihat jawaban benar
dan boleh menyesatkan peserta lain secara lisan. Peserta lain 100 poin bila
benar; penyusup 150 poin bila mayoritas peserta lain menjawab salah.
"""
from __future__ import annotations

from core import config
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult


class SabotageMechanic(BaseMechanic):
    name = "sabotage"
    label = "Penyusup"
    description = "Satu penyusup rahasia per ronde; dia untung kalau mayoritas salah."
    confirmed = False  # tidak dinamai Project Plan, masih usulan App Developer
    min_players = 3
    hint = "Satu orang jadi penyusup. Jangan percaya semua jawaban."
    rules = (
        "Satu peserta acak menjadi penyusup secara rahasia tiap ronde.",
        "Penyusup melihat jawaban benar dan boleh menyesatkan secara lisan.",
        "Peserta lain mendapat 100 poin untuk jawaban benar.",
        "Penyusup mendapat 150 poin tiap ronde yang mayoritas pesertanya salah.",
        "Identitas penyusup dibuka di akhir ronde.",
    )

    def setup(self, room: Room, start: bool = False) -> None:
        room.saboteur_id = None

    def prepare_round(self, room: Room) -> None:
        alive = sorted(room.alive_players(), key=lambda p: p.id)
        room.saboteur_id = room.rng.choice(alive).id if alive else None

    def can_submit(self, room: Room, player: Player) -> bool:
        return player.id != room.saboteur_id

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        correct = self.correct_players(room)
        sab = room.players.get(room.saboteur_id or "")
        others = [p for p in room.alive_players() if p.id != (sab.id if sab else None)]
        correct_others = [p for p in correct if p.id != (sab.id if sab else None)]
        deltas = {p.id: config.POINTS_CORRECT for p in correct_others}
        note = ""
        if sab is not None and others and len(correct_others) * 2 < len(others):
            deltas[sab.id] = config.SABOTEUR_POINTS
            note = f"Penyusup ronde ini berhasil: {sab.name} (mayoritas menjawab salah)."
        elif sab is not None:
            note = f"Penyusup ronde ini: {sab.name}, tapi mayoritas peserta menjawab benar."
        self.apply(room, deltas)
        return self.result(room, deltas, [], note)
