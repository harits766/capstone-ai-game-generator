"""Mekanik Kuis Kilat (sama dengan versi solo Sigmagenk Arena).

Pilihan ganda. Jawaban benar dapat 10 poin + bonus kecepatan sampai 10 poin
(10 x sisa waktu / durasi jawab) + bonus streak 2 poin per jawaban benar
beruntun (maks +6). Salah atau tidak menjawab mereset streak. Poin peserta
juga masuk ke kubunya.
"""
from __future__ import annotations

from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Room, RoundResult

BASE_POINTS = 10
SPEED_POINTS = 10
STREAK_STEP = 2
STREAK_CAP = 3


class KuisMechanic(BaseMechanic):
    name = "kuis"
    label = "Kuis Kilat"
    description = "Soal pilihan ganda kilat: makin cepat makin besar poin, benar beruntun dapat bonus streak."
    has_teams = True
    hint = "Jawab secepat mungkin. Benar beruntun = bonus streak 🔥."
    rules = (
        "Peserta dibagi ke dua kubu saat game dimulai.",
        "Soal muncul di HP semua orang, pilih jawaban secepat mungkin.",
        "Benar = 10 poin + bonus kecepatan sampai 10 poin (poin turun tiap detik).",
        "Benar beruntun = bonus streak 🔥 +2 per soal (maks +6). Salah mereset streak.",
        "Poin kamu juga masuk ke kubu kamu.",
    )

    def __init__(self) -> None:
        self.streak: dict[str, int] = {}

    def setup(self, room: Room, start: bool = False) -> None:
        if start:
            roles.assign_teams(room)
            self.streak = {}

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        deltas: dict[str, int] = {}
        total = max(1, room.step_seconds)
        best = []
        for p in room.alive_players():
            picked = room.answers.get(p.id)
            if picked is None or picked != q.answer_index:
                self.streak[p.id] = 0
                continue
            self.streak[p.id] = self.streak.get(p.id, 0) + 1
            t = room.answer_times.get(p.id, room.deadline or 0)
            frac = max(0.0, min(1.0, ((room.deadline or t) - t) / total))
            streak_bonus = min(self.streak[p.id] - 1, STREAK_CAP) * STREAK_STEP
            deltas[p.id] = BASE_POINTS + round(SPEED_POINTS * frac) + streak_bonus
            if self.streak[p.id] > 1:
                best.append(f"🔥 {p.name} streak {self.streak[p.id]}")
        roles.award(room, deltas)
        return self.result(room, deltas, [], note=" · ".join(best[:5]))
