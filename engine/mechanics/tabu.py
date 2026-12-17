"""Mekanik Tabu Kilat (sama dengan versi solo Sigmagenk Arena).

Satu ronde = satu giliran kubu. Penjelas (bergilir di dalam kubu) melihat
kartu: kata rahasia + 4 kata terlarang. Dia menjelaskan secara lisan, kubunya
menebak dengan teriak. Penjelas menekan ✅ BENER atau ⏭️ SKIP untuk lanjut ke
kartu berikutnya. Kubu lawan ikut melihat kartu dan SATU orang di antaranya
memegang tombol 🚨 BUZZ bila penjelas keceplosan.

Poin giliran = maks(0, benar x 3 - buzz x 2) untuk penjelas (dan kubunya);
pemegang BUZZ +2 per buzz. Format kartu: prompt = kata rahasia, options = kata
terlarang. Kartu dipakai bergantian; bila habis, diulang dari awal.
"""
from __future__ import annotations

import math

from core import config
from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Board, Panel, Player, Room, RoundResult
from core.contracts import Question, ValidationError

CARDS_PER_TURN = 5
OK_POINTS = 3
BUZZ_PENALTY = 2
BUZZ_POINTS = 2
BUZZ_DEBOUNCE = 1.5


class TabuMechanic(BaseMechanic):
    name = "tabu"
    label = "Tabu Kilat"
    description = "Jelaskan kata rahasia tanpa kata terlarang; kubu lawan pegang tombol BUZZ."
    uses_choices = False
    has_teams = True
    min_players = 4
    hint = "Penjelas: jelasin tanpa kata terlarang. Kubu lawan: siap BUZZ!"
    rules = (
        "Peserta dibagi ke dua kubu, giliran bergantian antar kubu.",
        "Satu penjelas dari kubu yang main melihat kata rahasia + 4 kata terlarang.",
        "Penjelas jelasin secara lisan, kubunya teriak jawaban. Benar tekan ✅, susah tekan ⏭️.",
        "Kubu lawan ikut lihat kartunya. Satu orang pegang 🚨 BUZZ kalau penjelas nyebut kata terlarang.",
        "Poin giliran = benar x 3 - buzz x 2. Pemegang BUZZ +2 per buzz.",
    )

    def __init__(self) -> None:
        self.rot: dict[int, int] = {}
        self.order: list[int] = []
        self.pos = 0
        self.team = 0
        self.explainer_id: str | None = None
        self.buzzer_id: str | None = None
        self.got = self.buzz = self.skip = 0
        self.log: list[tuple[str, str, str]] = []
        self.last_at: float | None = None

    # ------------------------------------------------------------ giliran
    def total_rounds(self, room: Room) -> int:
        turns = max(2, math.ceil(room.spec.rounds / CARDS_PER_TURN))
        turns += turns % 2  # tiap kubu kebagian sama
        return min(turns, config.MAX_ROUNDS)

    def setup(self, room: Room, start: bool = False) -> None:
        self.order = list(range(len(room.spec.questions)))
        room.rng.shuffle(self.order)
        if start:
            roles.assign_teams(room)

    def question(self, room: Room) -> Question:
        idx = self.order[self.pos % len(self.order)] if self.order else 0
        return room.spec.questions[idx]

    def prepare_round(self, room: Room) -> None:
        self.team = (room.round_no - 1) % len(config.KUBU_TEAM_NAMES)
        ex = roles.next_in_team(room, self.team, self.rot)
        self.explainer_id = ex.id if ex else None
        rivals = roles.team_members(room, roles.other_team(self.team))
        self.buzzer_id = room.rng.choice(rivals).id if rivals else None
        self.got = self.buzz = self.skip = 0
        self.log = []
        self.last_at = None

    def input_kind(self, room: Room, player: Player) -> str:
        return "actions" if player.id in (self.explainer_id, self.buzzer_id) else "wait"

    def step_done(self, room: Room) -> bool:
        return False  # giliran selesai saat timer habis

    def act(self, room: Room, player: Player, action: str, now: float, arg: int | None) -> None:
        if action in ("ok", "skip"):
            if player.id != self.explainer_id:
                raise ValidationError("Hanya penjelas yang bisa menekan tombol ini.")
        elif action == "buzz":
            if player.id != self.buzzer_id:
                raise ValidationError("Tombol BUZZ dipegang orang lain.")
            if self.last_at is not None and now - self.last_at < BUZZ_DEBOUNCE:
                return
        else:
            raise ValidationError("Aksi tidak dikenal.")
        if arg is not None and arg != self.pos:
            return  # ketukan untuk kartu yang sudah lewat
        self.last_at = now
        self.log.append((room.question().prompt, action, player.id))
        self.pos += 1
        if action == "ok":
            self.got += 1
        elif action == "skip":
            self.skip += 1
        else:
            self.buzz += 1

    # ------------------------------------------------------------- skor
    def points(self) -> int:
        return max(0, self.got * OK_POINTS - self.buzz * BUZZ_PENALTY)

    def score_round(self, room: Room) -> RoundResult:
        deltas: dict[str, int] = {}
        pts = self.points()
        if pts and self.explainer_id:
            deltas[self.explainer_id] = pts
        for _, action, by in self.log:
            if action == "buzz":
                deltas[by] = deltas.get(by, 0) + BUZZ_POINTS
        roles.award(room, deltas)
        ex = room.players.get(self.explainer_id or "")
        icon = {"ok": "✅", "skip": "⏭️", "buzz": "🚨"}
        lines = [f"{icon[a]} {w}" for w, a, _ in self.log]
        note = (f"{roles.team_label(self.team)} +{pts} (✅ {self.got} · 🚨 {self.buzz} · ⏭️ {self.skip})"
                + (f", penjelas {ex.name}" if ex else ""))
        return self.result(room, deltas, [], note=note, lines=lines)

    # -------------------------------------------------------- tampilan
    def _score_line(self) -> str:
        return f"✅ {self.got} · 🚨 {self.buzz} · ⏭️ {self.skip}"

    def panel(self, room: Room, player: Player) -> Panel:
        from engine.room import Phase

        ex = room.players.get(self.explainer_id or "")
        bz = room.players.get(self.buzzer_id or "")
        ex_name = ex.name if ex else "-"
        playing = room.phase is Phase.ANSWER
        card = room.question()
        bans = ", ".join(card.options)
        if player.id == self.explainer_id:
            if not playing:
                return Panel("wait", "🎤 Kamu yang jelasin!",
                             ("Jangan sebut kata terlarang. Kubu lawan ngawasin.",))
            return Panel("actions", f"Jelasin: {card.prompt}",
                         (f"🚫 JANGAN sebut: {bans}", self._score_line()),
                         (("ok", "✅ BENER"), ("skip", "⏭️ SKIP")), arg=self.pos)
        if player.team == self.team:
            return Panel("wait", "🗣️ TEBAK!",
                         (f"{ex_name} lagi jelasin. Teriak jawabannya!", self._score_line()))
        lines = [f"{ex_name} lagi jelasin: **{card.prompt}**", f"Kalau dia nyebut salah satu ini, BUZZ: {bans}",
                 self._score_line()]
        if not playing:
            return Panel("wait", "👀 Kamu bagian ngawasin", ("Siap-siap pencet BUZZ!",))
        if player.id == self.buzzer_id:
            return Panel("actions", "🚨 Kamu pemegang BUZZ", tuple(lines),
                         (("buzz", "🚨 BUZZ!"),), arg=self.pos)
        lines.append(f"Tombol BUZZ dipegang {bz.name if bz else '-'}. Teriakin dia kalau penjelas keceplosan!")
        return Panel("wait", "👀 Kubu lawan lagi main", tuple(lines))

    def board(self, room: Room) -> Board:
        ex = room.players.get(self.explainer_id or "")
        bz = room.players.get(self.buzzer_id or "")
        return Board(
            title=f"Giliran {roles.team_label(self.team)} · {ex.name if ex else '-'} jelasin",
            lines=(f"🚨 Pemegang BUZZ: {bz.name if bz else '-'}", self._score_line()),
        )
