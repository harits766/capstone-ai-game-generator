"""Mekanik Satu Frekuensi (sama dengan versi solo Sigmagenk Arena).

Muncul pertanyaan jawaban bebas (mis. "Sebut 1 menu sahur paling aman").
Semua peserta mengetik jawaban di HP (maks 30 karakter). Jawaban dikelompokkan
otomatis (huruf kecil, tanpa aksen/tanda baca); host boleh menggabungkan
kelompok yang maksudnya sama. Kelompok terbanyak (minimal 2 orang) menang:
5 poin bila satu kelompok menang sendiri, 3 poin bila seri. Format soal:
prompt = pertanyaan; options hanya placeholder (tidak ditampilkan).
"""
from __future__ import annotations

from typing import Any

from engine.mechanics import roles
from engine.mechanics.base import BaseMechanic
from engine.room import Board, Panel, Player, Room, RoundResult
from core.contracts import ValidationError

MAX_ANSWER_CHARS = 30
GROUP_SECONDS = 20
WIN_SOLO = 5
WIN_TIE = 3


class FrekuensiMechanic(BaseMechanic):
    name = "frekuensi"
    label = "Satu Frekuensi"
    description = "Ketik jawaban yang menurutmu paling banyak dipilih orang. Jawaban terbanyak menang."
    uses_choices = False
    has_teams = True
    min_players = 3
    hint = "Bukan soal benar-salah: samain jawaban sama kebanyakan orang."
    rules = (
        "Muncul pertanyaan jawaban bebas, misal 'Sebut 1 menu sahur'.",
        "Ketik jawaban yang menurut kamu bakal paling banyak ditulis orang lain.",
        "Jawaban yang sama dikelompokkan otomatis; host boleh gabungin yang maksudnya sama.",
        "Kelompok terbanyak (minimal 2 orang) menang: 5 poin, atau 3 poin kalau seri.",
        "Poin kamu juga masuk ke kubu kamu.",
    )

    def __init__(self) -> None:
        self.groups: dict[str, dict[str, Any]] = {}
        self.win: list[str] = []

    def setup(self, room: Room, start: bool = False) -> None:
        if start:
            roles.assign_teams(room)

    def prepare_round(self, room: Room) -> None:
        self.groups = {}
        self.win = []

    def first_step(self, room: Room) -> str:
        return "tulis"

    def input_kind(self, room: Room, player: Player) -> str:
        return "text" if room.step == "tulis" else "wait"

    def accept(self, room: Room, player: Player, value: Any) -> str:
        text = " ".join(str(value or "").split())[:MAX_ANSWER_CHARS]
        if not roles.norm(text):
            raise ValidationError("Jawaban tidak boleh kosong.")
        return text

    def step_done(self, room: Room) -> bool:
        return room.step == "tulis" and super().step_done(room)

    def next_step(self, room: Room, now: float) -> tuple[str, int] | None:
        if room.step != "tulis":
            return None
        groups: dict[str, dict[str, Any]] = {}
        for pid, text in room.inputs.items():
            key = roles.norm(text)
            groups.setdefault(key, {"label": text, "ids": []})["ids"].append(pid)
        self.groups = groups
        if not groups:
            return None
        return "kelompok", GROUP_SECONDS

    def host_act(self, room: Room, action: str, payload: Any, now: float) -> bool:
        if action != "merge" or room.step != "kelompok":
            raise ValidationError("Gabung jawaban hanya bisa saat host mengecek kelompok.")
        keys = [k for k in (payload or []) if k in self.groups]
        if len(keys) < 2:
            raise ValidationError("Pilih minimal 2 kelompok untuk digabung.")
        head = max(keys, key=lambda k: len(self.groups[k]["ids"]))
        for k in keys:
            if k != head:
                self.groups[head]["ids"].extend(self.groups.pop(k)["ids"])
        return False

    def _sorted(self) -> list[tuple[str, dict[str, Any]]]:
        return sorted(self.groups.items(), key=lambda kv: (-len(kv[1]["ids"]), kv[0]))

    def score_round(self, room: Room) -> RoundResult:
        q = room.question()
        ranked = self._sorted()
        top = len(ranked[0][1]["ids"]) if ranked else 0
        self.win = [k for k, g in ranked if len(g["ids"]) == top] if top > 1 else []
        pts = WIN_SOLO if len(self.win) == 1 else WIN_TIE
        deltas = {pid: pts for k in self.win for pid in self.groups[k]["ids"]}
        roles.award(room, deltas)
        lines = [f"{'👑 ' if k in self.win else ''}{g['label']} — {len(g['ids'])} orang" for k, g in ranked]
        if self.win:
            note = f"Jawaban terbanyak: {', '.join(self.groups[k]['label'] for k in self.win)} (+{pts} poin)."
        elif ranked:
            note = "Semua jawaban beda, nggak ada yang satu frekuensi 😅"
        else:
            note = "Tidak ada yang menjawab ronde ini."
        return self.result(room, deltas, [], note=f"{q.prompt} · {note}", lines=lines)

    # -------------------------------------------------------- tampilan
    def panel(self, room: Room, player: Player) -> Panel:
        q = room.question()
        if room.step == "tulis":
            mine = room.inputs.get(player.id)
            if mine:
                return Panel("text", q.prompt, (f"Jawaban kamu: **{mine}**. Tunggu yang lain...",),
                             done=True, value=mine)
            return Panel("text", q.prompt, ("Tulis jawaban yang menurutmu paling banyak ditulis orang.",))
        return Panel("wait", q.prompt, ("Host lagi ngecek jawaban yang kembar...",))

    def board(self, room: Room) -> Board:
        q = room.question()
        if room.step == "kelompok":
            ranked = self._sorted()
            return Board(
                title=q.prompt,
                lines=tuple(f"{g['label']} — {len(g['ids'])} orang" for _, g in ranked),
                actions=(("merge", "🔗 Gabungin yang dipilih"),),
                merge_options=tuple((k, f"{g['label']} ({len(g['ids'])})") for k, g in ranked),
            )
        return Board(title=q.prompt, lines=(f"{len(room.inputs)}/{len(room.alive_players())} sudah jawab",))
