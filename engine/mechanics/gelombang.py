"""Mekanik Gelombang Pikiran (sama dengan versi solo Sigmagenk Arena).

Satu ronde = satu giliran kubu. Muncul dua kutub (mis. "Hal Sepele ↔ Bikin
Overthinking"). Si Cenayang (bergilir di dalam kubu) melihat posisi target
rahasia 5-95 lalu mengetik 1 clue. Kubunya menggeser slider 0-100 di HP;
rata-ratanya jadi tebakan. Kubu lawan lalu menebak: target lebih kiri atau
kanan dari jarum? Skor jarak d = |target - tebakan|: d<=4 -> 4, d<=10 -> 3,
d<=17 -> 2, selain itu 0, untuk penebak dan cenayang. Kubu lawan +1 bila arah
benar dan d > 4. Format soal: options = [kutub kiri, kutub kanan].
"""
from __future__ import annotations

from typing import Any

from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Board, Panel, Player, Room, RoundResult
from core import config
from core.contracts import ValidationError

GUESS_SECONDS = 45
STEAL_SECONDS = 15
MAX_CLUE_CHARS = 60


def zone_points(distance: int) -> int:
    return 4 if distance <= 4 else 3 if distance <= 10 else 2 if distance <= 17 else 0


class GelombangMechanic(BaseMechanic):
    name = "gelombang"
    label = "Gelombang Pikiran"
    description = "Cenayang kasih 1 clue, kubunya geser slider nebak posisi rahasia di spektrum."
    uses_choices = False
    has_teams = True
    min_players = 4
    hint = "Dengerin clue cenayang, geser slider ke posisi yang pas."
    rules = (
        'Muncul 2 kutub, misal "Hal Sepele ↔ Bikin Overthinking Seminggu".',
        "Si Cenayang lihat posisi target rahasia (0-100) dan kasih 1 clue.",
        "Kubunya diskusi & geser slider di HP, rata-ratanya jadi tebakan.",
        "Kubu lawan nebak: target lebih kiri atau kanan? Bener = +1.",
        "Jarak <=4: 4 poin, <=10: 3 poin, <=17: 2 poin untuk kubu penebak dan cenayang.",
    )

    def __init__(self) -> None:
        self.rot: dict[int, int] = {}
        self.team = 0
        self.psychic_id: str | None = None
        self.target = 50
        self.clue = ""
        self.guess: int | None = None
        self.steals: dict[str, str] = {}
        self.last: dict[str, Any] = {}

    def setup(self, room: Room, start: bool = False) -> None:
        if start:
            roles.assign_teams(room)

    def poles(self, room: Room) -> tuple[str, str]:
        q = room.question()
        return q.options[0], q.options[1]

    def prepare_round(self, room: Room) -> None:
        self.team = (room.round_no - 1) % len(config.KUBU_TEAM_NAMES)
        ps = roles.next_in_team(room, self.team, self.rot)
        self.psychic_id = ps.id if ps else None
        self.target = room.rng.randint(5, 95)
        self.clue = ""
        self.guess = None
        self.steals = {}

    def first_step(self, room: Room) -> str:
        return "clue"

    def _guessers(self, room: Room) -> list[Player]:
        return [p for p in roles.team_members(room, self.team) if p.id != self.psychic_id]

    def _stealers(self, room: Room) -> list[Player]:
        return roles.team_members(room, roles.other_team(self.team))

    def input_kind(self, room: Room, player: Player) -> str:
        if room.step == "clue":
            return "text" if player.id == self.psychic_id else "wait"
        if room.step == "tebak":
            return "slider" if player.team == self.team and player.id != self.psychic_id else "wait"
        if room.step == "curi":
            return "direction" if player.team == roles.other_team(self.team) else "wait"
        return "wait"

    def allow_change(self, room: Room) -> bool:
        return room.step == "tebak"

    def accept(self, room: Room, player: Player, value: Any) -> Any:
        if room.step == "clue":
            clue = " ".join(str(value or "").split())[:MAX_CLUE_CHARS]
            if not clue:
                raise ValidationError("Clue tidak boleh kosong.")
            return clue
        if room.step == "tebak":
            try:
                return max(0, min(100, int(value)))
            except (TypeError, ValueError):
                raise ValidationError("Nilai slider harus 0-100.") from None
        if value not in ("L", "R"):
            raise ValidationError("Pilih kiri atau kanan.")
        return value

    def step_done(self, room: Room) -> bool:
        if room.step == "tebak":
            members = self._guessers(room)
            return bool(members) and all(p.id in room.inputs for p in members)
        return super().step_done(room)

    def team_average(self, room: Room) -> int | None:
        vals = [v for pid, v in room.inputs.items() if isinstance(v, int)]
        return round(sum(vals) / len(vals)) if vals else None

    def next_step(self, room: Room, now: float) -> tuple[str, int] | None:
        if room.step == "clue":
            self.clue = room.inputs.get(self.psychic_id or "", "") or "(cenayang nggak kasih clue)"
            return "tebak", GUESS_SECONDS
        if room.step == "tebak":
            avg = self.team_average(room)
            self.guess = 50 if avg is None else avg
            return ("curi", STEAL_SECONDS) if self._stealers(room) else None
        if room.step == "curi":
            self.steals = dict(room.inputs)
        return None

    def score_round(self, room: Room) -> RoundResult:
        guess = 50 if self.guess is None else self.guess
        dist = abs(self.target - guess)
        pts = zone_points(dist)
        deltas: dict[str, int] = {}
        if pts:
            for p in self._guessers(room):
                deltas[p.id] = pts
            if self.psychic_id:
                deltas[self.psychic_id] = pts
        direction = "L" if self.target < guess else "R"
        stole = [pid for pid, d in self.steals.items() if d == direction and dist > 4]
        for pid in stole:
            deltas[pid] = deltas.get(pid, 0) + 1
        roles.award(room, deltas)
        left, right = self.poles(room)
        self.last = {"target": self.target, "guess": guess, "pts": pts, "stole": len(stole)}
        note = (f"Target {self.target} · tebakan {guess} → +{pts} buat {roles.team_label(self.team)}"
                + (f" · {len(stole)} orang kubu lawan curi +1" if stole else ""))
        lines = [f"⬅️ {left} · {right} ➡️", f"🔮 Clue: \"{self.clue}\"",
                 f"🎯 Target: {self.target} · 📍 Tebakan: {guess} (jarak {dist})"]
        return self.result(room, deltas, [], note=note, lines=lines)

    # -------------------------------------------------------- tampilan
    def _head(self, room: Room) -> str:
        left, right = self.poles(room)
        return f"⬅️ {left}  ·  {right} ➡️"

    def panel(self, room: Room, player: Player) -> Panel:
        from engine.room import Phase

        head = self._head(room)
        ps = room.players.get(self.psychic_id or "")
        ps_name = ps.name if ps else "-"
        my_team = player.team == self.team
        if room.phase is not Phase.ANSWER or room.step == "clue":
            if player.id == self.psychic_id:
                if room.phase is not Phase.ANSWER:
                    return Panel("wait", "🔮 Kamu Si Cenayang!", (head, "Sebentar lagi target muncul."))
                sent = room.inputs.get(player.id)
                return Panel("text", "🔮 Kamu Si Cenayang", (
                    head, f"Target: **{self.target}** (0 = paling kiri, 100 = paling kanan).",
                    "Kasih 1 clue yang posisinya kira-kira di situ."), done=bool(sent), value=sent)
            return Panel("wait", f"🔮 {ps_name} lagi mikirin clue...", (
                head, "Kamu bagian nebak, siap-siap!" if my_team
                else "Kubu lawan yang nebak, kamu bisa curi poin nanti."))
        clue = f"🔮 Clue: \"{self.clue}\""
        if room.step == "tebak":
            if my_team and player.id != self.psychic_id:
                avg = self.team_average(room)
                return Panel("slider", "Geser ke posisi target", (
                    clue, head, f"Rata-rata kubu sekarang: {avg if avg is not None else '-'}"),
                    done=player.id in room.inputs, value=room.inputs.get(player.id, 50))
            if player.id == self.psychic_id:
                return Panel("wait", "🤐 Kamu Si Cenayang, diem aja ya", (clue, head))
            return Panel("wait", "Kubu lawan lagi nebak...", (
                clue, head, "Dengerin diskusinya buat curi poin!"))
        if room.step == "curi" and player.team == roles.other_team(self.team):
            return Panel("direction", "Target aslinya lebih kiri atau kanan dari jarum?", (
                clue, head, f"Jarum kubu lawan di **{self.guess}**."),
                (("L", "⬅️ Lebih kiri"), ("R", "Lebih kanan ➡️")),
                done=player.id in room.inputs, value=room.inputs.get(player.id))
        return Panel("wait", "Kubu lawan lagi nebak arah...", (clue, head, f"Jarum di **{self.guess}**."))

    def board(self, room: Room) -> Board:
        ps = room.players.get(self.psychic_id or "")
        lines = [self._head(room)]
        if room.step != "clue" and self.clue:
            lines.append(f"🔮 Clue: \"{self.clue}\"")
        if room.step == "tebak":
            avg = self.team_average(room)
            lines.append(f"Rata-rata kubu: {avg if avg is not None else '-'} "
                         f"({len(room.inputs)}/{len(self._guessers(room))} sudah geser)")
        if room.step == "curi":
            lines.append(f"Jarum: {self.guess} · {roles.team_label(roles.other_team(self.team))} "
                         f"nebak kiri/kanan ({len(room.inputs)}/{len(self._stealers(room))})")
        return Board(title=f"{roles.team_label(self.team)} · cenayang {ps.name if ps else '-'}",
                     lines=tuple(lines))
