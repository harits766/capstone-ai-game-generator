"""Helper bersama game library versi Sigmagenk Arena: kubu, giliran, poin, normalisasi teks.

Dipakai mekanik Kuis Kilat, Tabu Kilat, Satu Frekuensi, Undercover, dan Gelombang Pikiran.
"""
from __future__ import annotations

import unicodedata

from core import config
from engine.room import Player, Room


def assign_teams(room: Room) -> None:
    """Bagi peserta rata ke dua kubu (urutan acak)."""
    order = list(room.players.values())
    room.rng.shuffle(order)
    for i, player in enumerate(order):
        player.team = i % len(config.KUBU_TEAM_NAMES)
    room.team_totals = {i: 0.0 for i in range(len(config.KUBU_TEAM_NAMES))}


def team_members(room: Room, team: int) -> list[Player]:
    return sorted((p for p in room.players.values() if p.team == team), key=lambda p: p.id)


def other_team(team: int) -> int:
    return (team + 1) % len(config.KUBU_TEAM_NAMES)


def next_in_team(room: Room, team: int, rot: dict[int, int]) -> Player | None:
    """Giliran bergilir di dalam kubu (penjelas Tabu, cenayang Gelombang)."""
    members = team_members(room, team) or sorted(room.players.values(), key=lambda p: p.id)
    if not members:
        return None
    player = members[rot.get(team, 0) % len(members)]
    rot[team] = rot.get(team, 0) + 1
    return player


def award(room: Room, deltas: dict[str, int]) -> None:
    """Tambah poin peserta; poin juga masuk ke kubunya (seperti versi solo)."""
    for pid, pts in deltas.items():
        player = room.players.get(pid)
        if player is None or pts <= 0:
            continue
        player.score += int(pts)
        player.correct_rounds += 1
        if player.team is not None and room.team_totals is not None:
            room.team_totals[player.team] = room.team_totals.get(player.team, 0.0) + pts


def norm(text: str) -> str:
    """Huruf kecil, tanpa aksen, tanpa spasi/tanda baca berlebih (samakan jawaban)."""
    t = unicodedata.normalize("NFD", str(text or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = "".join(ch if ch.isalnum() else " " for ch in t)
    return " ".join(t.split())


def team_label(team: int | None) -> str:
    if team is None:
        return ""
    return config.KUBU_TEAM_NAMES[team % len(config.KUBU_TEAM_NAMES)]
