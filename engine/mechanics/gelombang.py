"""Mekanik Gelombang Pikiran: tebak titik target di spektrum dari petunjuk pemandu.

Format soal: prompt = spektrum (mis. "Dingin ↔ Panas"), options = pita spektrum
berurutan dari ujung kiri ke kanan, answer_index = pita target, secret =
contoh petunjuk (opsional). Pemandu bergilir antar kubu, melihat pita target,
lalu memberi SATU petunjuk lisan. Peserta lain menebak pita: tepat 100 poin,
meleset satu pita 50 poin. Pemandu 20 poin per penebak yang tepat/dekat (maks 150).
"""
from __future__ import annotations

from core import config
from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Player, Room, RoundResult


class GelombangMechanic(BaseMechanic):
    name = "gelombang"
    label = "Gelombang Pikiran"
    description = "Pemandu memberi satu petunjuk; tebak posisi target di spektrum."
    min_players = 4
    hint = "Dengarkan petunjuk pemandu, tebak posisinya di spektrum."
    rules = (
        "Peserta dibagi ke dua kubu saat game dimulai.",
        "Tiap ronde satu pemandu bergiliran dari kubu yang berbeda melihat posisi target di spektrum.",
        "Pemandu memberi satu petunjuk lisan (satu kata atau satu kalimat pendek).",
        "Peserta lain memilih posisi di spektrum lewat HP.",
        "Tepat 100 poin, meleset satu posisi 50 poin.",
        "Pemandu dapat 20 poin per penebak yang tepat atau dekat, kubu dengan rata-rata tertinggi menang.",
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
        example = f" Contoh petunjuk: {q.secret}." if q.secret else ""
        room.notes[guide.id] = (
            f"🎯 Kamu PEMANDU ronde ini ({guide.team_name}). Spektrum: {q.prompt}. "
            f"Target: **{q.answer}** (posisi {q.answer_index + 1} dari {len(q.options)}). "
            f"Beri satu petunjuk lisan.{example}"
        )

    def can_submit(self, room: Room, player: Player) -> bool:
        return player.id != self.guide_id

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        guide = room.players.get(self.guide_id or "")
        deltas: dict[str, int] = {}
        good = 0
        exact = []
        for pid, idx in room.answers.items():
            gap = abs(idx - q.answer_index)
            if gap == 0:
                deltas[pid] = config.POINTS_CORRECT
                exact.append(pid)
            elif gap == 1:
                deltas[pid] = config.NEAR_MISS_POINTS
            else:
                continue
            good += 1
        if guide is not None and good:
            deltas[guide.id] = min(config.GUIDE_MAX_POINTS, config.GUIDE_POINTS_PER_HIT * good)
        for pid, pts in deltas.items():
            room.players[pid].score += pts
        for pid in exact:
            room.players[pid].correct_rounds += 1
        roles.add_team_average(room, deltas)
        note = f"Pemandu: {guide.name}. {len(exact)} tepat, {good - len(exact)} dekat." if guide else ""
        return self.result(room, deltas, [], note)
