"""RoomStore: registry room in-process dengan lock, version, dan eviction.

Dipakai lewat st.cache_resource (satu proses Streamlit Cloud = satu store).
Modul ini tidak import streamlit supaya bisa diuji dengan pytest.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from core import config
from core.contracts import Question, RoomSpec, ValidationError
from engine.room import Board, Panel, Phase, Room, RoundResult

FINISHED_RETENTION_SECONDS = 10 * 60


@dataclass(frozen=True)
class PlayerView:
    id: str
    name: str
    score: int
    alive: bool
    team_name: str
    correct_rounds: int
    answered: bool


@dataclass(frozen=True)
class RoomView:
    """Snapshot beku room untuk UI. Diambil di dalam lock."""

    code: str
    phase: Phase
    phase_label: str
    round_no: int
    total_rounds: int
    version: int
    deadline: float | None
    server_now: float
    seconds_left: int
    game_title: str
    mechanic: str
    seconds_per_round: int
    max_players: int
    players: list[PlayerView] = field(default_factory=list)
    question: Question | None = None
    counts: list[int] = field(default_factory=list)
    answered_count: int = 0
    alive_count: int = 0
    team_totals: list[tuple[str, float]] = field(default_factory=list)
    last_result: RoundResult | None = None
    # Peran rahasia ronde ini: pesan per peserta dan peserta yang tidak menjawab
    # (pemandu Tabu Kilat/Gelombang Pikiran, penyusup Undercover).
    notes: dict[str, str] = field(default_factory=dict)
    spectators: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    is_finished: bool = False
    game_id: str = ""
    is_custom: bool = False
    # Game library versi solo: input teks/slider/voting/tombol per peserta + layar host.
    uses_choices: bool = True
    has_teams: bool = False
    step: str = ""
    step_seconds: int = 0
    panels: dict[str, Panel] = field(default_factory=dict)
    board: Board | None = None
    paused: bool = False


class RoomStore:
    def __init__(self, clock: Callable[[], float] = time.time,
                 max_rooms: int = config.MAX_ACTIVE_ROOMS,
                 idle_ttl: int = config.ROOM_IDLE_TTL_SECONDS):
        self._rooms: dict[str, Room] = {}
        self._lock = threading.RLock()
        self._clock = clock
        self.max_rooms = max_rooms
        self.idle_ttl = idle_ttl
        self.created_total = 0

    # ------------------------------------------------------------------ util
    def _now(self, now: float | None) -> float:
        return self._clock() if now is None else now

    def _evict(self, now: float) -> None:
        for code, room in list(self._rooms.items()):
            idle = now - room.last_activity > self.idle_ttl
            finished_stale = room.phase is Phase.FINAL and now - room.last_activity > FINISHED_RETENTION_SECONDS
            if idle or finished_stale:
                del self._rooms[code]

    def _active_count(self) -> int:
        return sum(1 for r in self._rooms.values() if r.phase is not Phase.FINAL)

    def _new_code(self) -> str:
        for _ in range(200):
            code = "".join(secrets_choice() for _ in range(config.ROOM_CODE_LENGTH))
            if code not in self._rooms:
                return code
        raise ValidationError("Gagal membuat kode room, coba lagi.")

    def _get(self, code: str) -> Room:
        room = self._rooms.get((code or "").strip().upper())
        if room is None:
            raise ValidationError("Room tidak ditemukan atau sudah dihapus.")
        return room

    def _require_host(self, room: Room, host_token: str) -> None:
        if not room.is_host(host_token):
            raise ValidationError("Hanya host room ini yang boleh melakukan aksi tersebut.")

    # --------------------------------------------------------------- public
    def create_room(self, spec: RoomSpec, now: float | None = None) -> Room:
        spec.validate()
        now = self._now(now)
        with self._lock:
            self._evict(now)
            if self._active_count() >= self.max_rooms:
                raise ValidationError(
                    f"Sudah ada {self.max_rooms} room aktif. Tunggu room lama selesai atau dihapus."
                )
            code = self._new_code()
            room = Room(code=code, host_token=uuid.uuid4().hex, spec=spec, now=now)
            self._rooms[code] = room
            self.created_total += 1
            return room

    def get(self, code: str) -> Room | None:
        with self._lock:
            return self._rooms.get((code or "").strip().upper())

    def view(self, code: str, now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            return self._snapshot(room, now)

    def _snapshot(self, room: Room, now: float) -> RoomView:
        q = room.question() if room.round_no >= 1 and room.phase is not Phase.LOBBY else None
        counts = room.counts(q) if q is not None else []
        return RoomView(
            code=room.code,
            phase=room.phase,
            phase_label=room.phase.label,
            round_no=room.round_no,
            total_rounds=room.total_rounds,
            version=room.version,
            deadline=room.deadline,
            server_now=now,
            seconds_left=room.seconds_left(now),
            game_title=room.game_title,
            mechanic=room.spec.game.mechanic,
            game_id=room.spec.game.game_id,
            is_custom=room.spec.game.is_custom,
            seconds_per_round=room.spec.seconds_per_round,
            max_players=min(room.spec.max_players, config.MAX_PLAYERS),
            players=[PlayerView(p.id, p.name, p.score, p.alive, p.team_name,
                                p.correct_rounds, p.id in room.answers)
                     for p in room.leaderboard()],
            question=q,
            counts=counts,
            answered_count=room.answered_count(),
            alive_count=len(room.alive_players()),
            team_totals=room.team_leaderboard(),
            last_result=room.results[-1] if room.results else None,
            notes=dict(room.notes) if q is not None else {},
            spectators=tuple(p.id for p in room.alive_players()
                             if q is not None and not room.mechanic.can_submit(room, p)),
            rules=tuple(room.spec.game.rules),
            is_finished=room.phase is Phase.FINAL,
            uses_choices=room.mechanic.uses_choices,
            has_teams=room.mechanic.has_teams,
            step=room.step,
            step_seconds=room.step_seconds,
            panels=self._panels(room, q),
            paused=room.paused,
            board=room.mechanic.board(room) if q is not None and not room.mechanic.uses_choices else None,
        )

    @staticmethod
    def _panels(room: Room, q: Question | None) -> dict[str, Panel]:
        if q is None or room.mechanic.uses_choices or room.phase not in (Phase.QUESTION, Phase.ANSWER):
            return {}
        out: dict[str, Panel] = {}
        for p in room.players.values():
            panel = room.mechanic.panel(room, p)
            if panel is not None:
                out[p.id] = panel
        return out

    # --------------------------------------------------------------- actions
    def join(self, code: str, name: str, now: float | None = None) -> tuple[RoomView, str]:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            player = room.join(name, now)
            return self._snapshot(room, now), player.id

    def start(self, code: str, host_token: str, version: int | None = None,
              now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            self._require_host(room, host_token)
            room.start(now, version)
            return self._snapshot(room, now)

    def advance(self, code: str, host_token: str, version: int | None = None,
                now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            self._require_host(room, host_token)
            room.advance(now, version)
            return self._snapshot(room, now)

    def end(self, code: str, host_token: str, version: int | None = None,
            now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            self._require_host(room, host_token)
            room.end(now, version)
            return self._snapshot(room, now)

    def submit(self, code: str, player_id: str, option_index: int,
               now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            room.submit(player_id, option_index, now)
            return self._snapshot(room, now)

    def send(self, code: str, player_id: str, value: Any, now: float | None = None) -> RoomView:
        """Input teks / slider / voting / arah untuk game library versi solo."""
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            room.send_input(player_id, value, now)
            return self._snapshot(room, now)

    def act(self, code: str, player_id: str, action: str, arg: int | None = None,
            now: float | None = None) -> RoomView:
        """Tombol instan peserta (Tabu Kilat: BENER / SKIP / BUZZ)."""
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            room.act(player_id, action, now, arg)
            return self._snapshot(room, now)

    def host_act(self, code: str, host_token: str, action: str, payload: Any = None,
                 version: int | None = None, now: float | None = None) -> RoomView:
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            self._require_host(room, host_token)
            room.host_act(action, payload, now, version)
            return self._snapshot(room, now)

    def control(self, code: str, host_token: str, action: str, value: int = 0,
                version: int | None = None, now: float | None = None) -> RoomView:
        """Kontrol waktu host: pause, resume, add_time (detik +/-), round_seconds."""
        now = self._now(now)
        with self._lock:
            room = self._get(code)
            self._require_host(room, host_token)
            if action == "pause":
                room.pause(now, version)
            elif action == "resume":
                room.resume(now, version)
            elif action == "add_time":
                room.add_time(value, now, version)
            elif action == "round_seconds":
                room.set_round_seconds(value, now, version)
            else:
                raise ValidationError("Kontrol host tidak dikenal.")
            return self._snapshot(room, now)

    def set_connected(self, code: str, player_id: str, connected: bool) -> None:
        with self._lock:
            room = self._rooms.get((code or "").upper())
            if room and player_id in room.players:
                room.players[player_id].connected = connected

    def tick_all(self, now: float | None = None) -> bool:
        """Maju otomatis semua room yang deadline-nya lewat. Dipanggil UI tiap polling."""
        now = self._now(now)
        changed = False
        with self._lock:
            self._evict(now)
            for room in list(self._rooms.values()):
                if room.tick(now):
                    changed = True
        return changed

    # ---------------------------------------------------------------- info
    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "rooms": len(self._rooms),
                "active": self._active_count(),
                "max_rooms": self.max_rooms,
                "created_total": self.created_total,
            }


def secrets_choice() -> str:
    import secrets

    return secrets.choice(config.ROOM_CODE_ALPHABET)
