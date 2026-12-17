"""Mekanik Satu Frekuensi: tebak jawaban yang dipilih kebanyakan orang.

Tidak ada jawaban benar. Semua peserta memilih; yang memilih opsi mayoritas
(termasuk bila seri) mendapat 100 poin. answer_index di soal diabaikan untuk
skor; pembahasan menandai opsi mayoritas. Skor kubu = persentase anggota yang
"satu frekuensi" dengan mayoritas.
"""
from __future__ import annotations

from core import config
from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Room, RoundResult


class FrekuensiMechanic(BaseMechanic):
    name = "frekuensi"
    label = "Satu Frekuensi"
    description = "Pilih jawaban yang menurutmu dipilih kebanyakan orang."
    min_players = 3
    hint = "Bukan soal benar-salah: samakan pikiran dengan mayoritas."
    rules = (
        "Peserta dibagi ke dua kubu saat game dimulai.",
        "Tiap ronde muncul pertanyaan pendapat dengan beberapa pilihan.",
        "Pilih jawaban yang menurutmu paling banyak dipilih peserta lain.",
        "Yang memilih jawaban mayoritas (termasuk bila seri) mendapat 100 poin.",
        "Skor kubu per ronde adalah persentase anggota yang satu frekuensi dengan mayoritas.",
    )

    def setup(self, room: Room, start: bool = False) -> None:
        if start:
            roles.assign_teams(room)

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        counts = room.counts(q)
        top = max(counts) if counts else 0
        majority = {i for i, c in enumerate(counts) if c == top and c > 0}
        deltas = {pid: config.POINTS_CORRECT for pid, idx in room.answers.items()
                  if idx in majority}
        for pid in deltas:
            room.players[pid].score += deltas[pid]
            room.players[pid].correct_rounds += 1
        for team in range(len(config.KUBU_TEAM_NAMES)):
            members = [p for p in room.alive_players() if p.team == team]
            if members:
                hit = sum(1 for p in members if p.id in deltas)
                room.team_totals[team] = room.team_totals.get(team, 0.0) + 100.0 * hit / len(members)
        reveal = min(majority) if majority else None
        if majority:
            names = ", ".join(q.options[i] for i in sorted(majority))
            note = f"Mayoritas memilih: {names} ({top} orang)."
        else:
            note = "Tidak ada yang menjawab ronde ini."
        return self.result(room, deltas, [], note, reveal_index=reveal)
