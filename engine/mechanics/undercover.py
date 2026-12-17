"""Mekanik Undercover: satu penyusup memegang kata yang mirip tapi berbeda.

Format soal: options = kata warga + kata penyusup + kata pengecoh,
answer_index = kata PENYUSUP, secret = kata WARGA (harus ada di options).
Tiap ronde satu penyusup acak. Semua orang melihat "kata kamu" di HP (penyusup
tidak diberi tahu dia penyusup), memberi petunjuk satu kata secara lisan, lalu
menebak kata mana yang dipegang "orang yang beda". Warga 100 poin bila menebak
kata penyusup. Penyusup 150 poin bila dia memilih kata warga (berhasil membaca
mayoritas) atau mayoritas warga salah tebak.
"""
from __future__ import annotations

from core import config
from engine.mechanics.base import BaseMechanic
from engine.room import Room, RoundResult


class UndercoverMechanic(BaseMechanic):
    name = "undercover"
    label = "Undercover"
    description = "Satu orang memegang kata berbeda. Temukan kata si penyusup."
    min_players = 4
    hint = "Beri petunjuk tentang katamu tanpa terlalu jelas."
    rules = (
        "Tiap ronde semua peserta mendapat kata di HP; satu penyusup acak mendapat kata yang mirip tapi berbeda.",
        "Penyusup tidak diberi tahu bahwa dia penyusup.",
        "Bergiliran beri petunjuk satu kata secara lisan tentang katamu.",
        "Lalu pilih di HP: kata mana yang dipegang orang yang berbeda?",
        "Warga 100 poin bila menebak kata penyusup.",
        "Penyusup 150 poin bila memilih kata warga atau mayoritas warga salah tebak.",
    )

    def __init__(self) -> None:
        self.undercover_id: str | None = None

    def prepare_round(self, room: Room) -> None:
        alive = sorted(room.alive_players(), key=lambda p: p.id)
        self.undercover_id = room.rng.choice(alive).id if alive else None
        q = room.question()
        civilian = q.secret or "(kata warga belum diisi)"
        for p in alive:
            word = q.answer if p.id == self.undercover_id else civilian
            room.notes[p.id] = f"🔤 Kata kamu ronde ini: **{word}**. Jangan sebut langsung!"

    def _civilian_index(self, room: Room) -> int | None:
        q = room.question()
        try:
            return q.options.index(q.secret)
        except ValueError:
            return None

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        uc = room.players.get(self.undercover_id or "")
        civilians = [p for p in room.alive_players() if p.id != self.undercover_id]
        hit = [p for p in civilians if room.answers.get(p.id) == q.answer_index]
        deltas = {p.id: config.POINTS_CORRECT for p in hit}
        civ_idx = self._civilian_index(room)
        note = ""
        if uc is not None:
            read_majority = civ_idx is not None and room.answers.get(uc.id) == civ_idx
            fooled = bool(civilians) and len(hit) * 2 < len(civilians)
            if read_majority or fooled:
                deltas[uc.id] = config.UNDERCOVER_POINTS
                note = f"Penyusup {uc.name} lolos! Kata penyusup: {q.answer}, kata warga: {q.secret}."
            else:
                note = f"Penyusup {uc.name} ketahuan. Kata penyusup: {q.answer}, kata warga: {q.secret}."
        for pid, pts in deltas.items():
            room.players[pid].score += pts
        for p in hit:
            p.correct_rounds += 1
        return self.result(room, deltas, [], note)
