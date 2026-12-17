"""Mekanik Undercover (sama dengan versi solo Sigmagenk Arena).

Satu ronde = satu permainan penuh dengan satu pasang kata. Peran diundi:
Warga (kata A), Undercover (kata B yang mirip, tidak tahu dirinya undercover),
dan Mr. White (tidak dapat kata; mulai 6 peserta). Bergiliran sebut 1 petunjuk
lisan, lalu voting di HP siapa yang paling mencurigakan. Suara terbanyak keluar
(seri = tidak ada yang keluar). Mr. White yang ketahuan boleh menebak kata
Warga; bila benar dia menang. Warga menang bila semua penyusup keluar;
penyusup menang bila jumlahnya >= warga. Poin: warga menang 5 (+2 bila masih
bertahan), undercover menang 8, Mr. White menang 12.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Board, Panel, Player, Room, RoundResult
from core.contracts import ValidationError

WHITE_SECONDS = 30
MAX_VOTES = 8
ROLE_NAME = {"w": "🙂 Warga", "u": "🕵️ Undercover", "x": "👻 Mr. White"}


def role_counts(n: int) -> tuple[int, int]:
    """(undercover, mr_white) default sesuai jumlah peserta."""
    return (2 if n >= 9 else 1), (1 if n >= 6 else 0)


class UndercoverMechanic(BaseMechanic):
    name = "undercover"
    label = "Undercover"
    description = "Ada yang pegang kata beda (dan Mr. White tanpa kata). Cari lewat petunjuk & voting."
    uses_choices = False
    min_players = 4
    hint = "Kasih petunjuk tentang katamu tanpa terlalu jelas, lalu vote yang mencurigakan."
    rules = (
        "Semua dapat kata rahasia di HP. Undercover dapat kata mirip tapi beda (dan nggak tahu dia undercover).",
        "Mulai 6 peserta ada Mr. White yang nggak dapat kata sama sekali.",
        "Gantian sebut 1 petunjuk secara lisan, lalu vote di HP siapa yang paling mencurigakan.",
        "Suara terbanyak keluar (seri = nggak ada yang keluar). Mr. White yang ketahuan boleh nebak kata Warga.",
        "Warga menang kalau semua penyusup keluar: 5 poin (+2 yang masih bertahan).",
        "Penyusup menang kalau jumlahnya >= warga: undercover 8 poin, Mr. White 12 poin.",
    )

    def __init__(self) -> None:
        self.roles: dict[str, str] = {}
        self.words: dict[str, str] = {}
        self.alive: list[str] = []
        self.order: list[str] = []
        self.vote_no = 1
        self.white_id: str | None = None
        self.white_ok = False
        self.winner: str | None = None
        self.events: list[str] = []

    def prepare_round(self, room: Room) -> None:
        q = room.question()
        a, b = q.options[0], q.options[1]
        if room.rng.random() < 0.5:
            a, b = b, a
        self.words = {"w": a, "u": b}
        ids = [p.id for p in room.players.values()]
        room.rng.shuffle(ids)
        nu, nx = role_counts(len(ids))
        self.roles = {pid: ("u" if i < nu else "x" if i < nu + nx else "w") for i, pid in enumerate(ids)}
        self.alive = list(ids)
        self.vote_no = 1
        self.white_id = None
        self.white_ok = False
        self.winner = None
        self.events = []
        self._new_order(room)

    def _new_order(self, room: Room) -> None:
        order = list(self.alive)
        room.rng.shuffle(order)
        if order and self.roles.get(order[0]) == "x" and len(order) > 1:
            order = order[1:] + order[:1]  # Mr. White tidak pernah mulai duluan
        self.order = order

    def first_step(self, room: Room) -> str:
        return "vote"

    def input_kind(self, room: Room, player: Player) -> str:
        if room.step == "vote":
            return "vote" if player.id in self.alive else "wait"
        if room.step == "white":
            return "text" if player.id == self.white_id else "wait"
        return "wait"

    def accept(self, room: Room, player: Player, value: Any) -> Any:
        if room.step == "white":
            guess = " ".join(str(value or "").split())[:30]
            if not guess:
                raise ValidationError("Tebakan tidak boleh kosong.")
            return guess
        if value not in self.alive or value == player.id:
            raise ValidationError("Pilih peserta lain yang masih main.")
        return value

    def _winner(self) -> str | None:
        bad = sum(1 for pid in self.alive if self.roles.get(pid) != "w")
        good = len(self.alive) - bad
        if bad == 0:
            return "w"
        if bad >= good:
            return "u"
        return None

    def _name(self, room: Room, pid: str | None) -> str:
        p = room.players.get(pid or "")
        return p.name if p else "-"

    def _after_out(self, room: Room) -> tuple[str, int] | None:
        self.winner = self._winner()
        if self.winner:
            return None
        self.vote_no += 1
        if self.vote_no > MAX_VOTES:
            self.winner = "u"  # penyusup bertahan sampai batas voting
            return None
        self._new_order(room)
        return "vote", room.spec.seconds_per_round

    def next_step(self, room: Room, now: float) -> tuple[str, int] | None:
        if room.step == "white":
            guess = room.inputs.get(self.white_id or "", "")
            if self.white_ok or (guess and roles.norm(guess) == roles.norm(self.words["w"])):
                self.winner = "x"
                self.events.append(f"👻 {self._name(room, self.white_id)} nebak \"{guess}\" dan BENER!")
                return None
            self.events.append(f"👻 {self._name(room, self.white_id)} nebak \"{guess or '-'}\", salah.")
            return self._after_out(room)
        tally = Counter(v for v in room.inputs.values() if v in self.alive)
        ranked = tally.most_common()
        if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
            self.events.append(f"Voting {self.vote_no}: suara seri, nggak ada yang keluar.")
            return self._after_out(room)
        out = ranked[0][0]
        self.alive.remove(out)
        role = self.roles.get(out, "w")
        self.events.append(f"Voting {self.vote_no}: {self._name(room, out)} keluar ({ranked[0][1]} suara)"
                           f", ternyata {ROLE_NAME[role]}.")
        if role == "x":
            self.white_id = out
            return "white", WHITE_SECONDS
        return self._after_out(room)

    def host_act(self, room: Room, action: str, payload: Any, now: float) -> bool:
        if action != "white_ok" or room.step != "white":
            raise ValidationError("Vonis Mr. White hanya saat dia menebak.")
        self.white_ok = True
        return True

    def score_round(self, room: Room) -> RoundResult:
        winner = self.winner or self._winner() or "u"
        deltas: dict[str, int] = {}
        for pid, role in self.roles.items():
            if winner == "w" and role == "w":
                deltas[pid] = 5 + (2 if pid in self.alive else 0)
            elif winner == "u" and role != "w":
                deltas[pid] = 8
            elif winner == "x" and role == "x":
                deltas[pid] = 12
        roles.award(room, deltas)
        title = {"w": "🎉 Warga menang!", "u": "😈 Penyusup menang!", "x": "👻 Mr. White menang!"}[winner]
        lines = list(self.events) + [
            f"Kata Warga: **{self.words['w']}** · kata Undercover: **{self.words['u']}**",
            "Peran: " + ", ".join(f"{self._name(room, pid)} {ROLE_NAME[r]}" for pid, r in self.roles.items()),
        ]
        return self.result(room, deltas, [], note=title, lines=lines)

    # -------------------------------------------------------- tampilan
    def _card(self, pid: str) -> str:
        role = self.roles.get(pid)
        if role == "x":
            return "👻 Kamu **Mr. White**: nggak dapat kata. Dengerin, pura-pura tahu!"
        if role is None:
            return ""
        return f"🔤 Kata kamu: **{self.words[role]}**. Jangan sebut langsung!"

    def panel(self, room: Room, player: Player) -> Panel:
        from engine.room import Phase

        card = self._card(player.id)
        order = "Urutan ngomong: " + " → ".join(self._name(room, pid) for pid in self.order)
        recent = tuple(self.events[-1:])
        if room.phase is not Phase.ANSWER:
            return Panel("wait", "🎭 Kartu kamu", (card, "Hafalin, jangan kasih lihat siapa-siapa."))
        if room.step == "white":
            if player.id == self.white_id:
                return Panel("text", "👻 Ketahuan! Tebak kata Warga", recent,
                             done=player.id in room.inputs, value=room.inputs.get(player.id))
            return Panel("wait", f"👻 {self._name(room, self.white_id)} itu Mr. White!",
                         recent + ("Dia lagi nebak kata Warga... kalau bener, dia menang!",))
        if player.id not in self.alive:
            return Panel("wait", "Kamu sudah keluar", recent + (order, "Tonton sampai selesai, jangan bocorin!"))
        options = tuple((pid, self._name(room, pid)) for pid in self.order if pid != player.id)
        mine = room.inputs.get(player.id)
        return Panel("vote", f"Voting {self.vote_no}: siapa paling mencurigakan?",
                     (card, order, "Sebut 1 petunjuk sesuai urutan, lalu vote.") + recent,
                     options, done=mine is not None, value=mine)

    def board(self, room: Room) -> Board:
        lines = ["Urutan ngomong: " + " → ".join(self._name(room, pid) for pid in self.order)]
        lines += self.events[-3:]
        actions: tuple[tuple[str, str], ...] = ()
        if room.step == "white":
            guess = room.inputs.get(self.white_id or "")
            lines.append(f"👻 Tebakan Mr. White: \"{guess}\"" if guess else "👻 Nunggu tebakan Mr. White...")
            actions = (("white_ok", "✅ Tebakan Mr. White bener"),)
        else:
            lines.append(f"{len(room.inputs)}/{len(self.alive)} sudah vote")
        return Board(title=f"Voting {self.vote_no} · {len(self.alive)} masih main", lines=tuple(lines),
                     actions=actions)
