"""Helper peran untuk mekanik game library: pembagian kubu, pemandu bergilir, skor kubu.

Dipakai mekanik Tabu Kilat, Satu Frekuensi, Undercover, dan Gelombang Pikiran.
"""
from __future__ import annotations

from core import config
from engine.room import Player, Room


def assign_teams(room: Room) -> None:
    """Bagi peserta rata ke dua kubu (sama dengan mekanik kubu)."""
    order = list(room.players.values())
    room.rng.shuffle(order)
    for i, player in enumerate(order):
        player.team = i % len(config.KUBU_TEAM_NAMES)
    room.team_totals = {i: 0.0 for i in range(len(config.KUBU_TEAM_NAMES))}


def rotate_guide(room: Room, by_team: bool = True) -> Player | None:
    """Pemandu ronde ini: bergantian antar kubu, bergilir di dalam kubu.

    Urutan ditentukan id peserta supaya deterministik dan semua kebagian.
    """
    alive = sorted(room.alive_players(), key=lambda p: p.id)
    if not alive:
        return None
    if by_team and any(p.team is not None for p in alive):
        n_teams = len(config.KUBU_TEAM_NAMES)
        team = (room.round_no - 1) % n_teams
        members = [p for p in alive if p.team == team] or alive
        turn = (room.round_no - 1) // n_teams
        return members[turn % len(members)]
    return alive[(room.round_no - 1) % len(alive)]


def add_team_average(room: Room, deltas: dict[str, int], exclude: set[str] | None = None) -> None:
    """Tambah skor kubu = rata-rata poin anggota kubu ronde ini (adil untuk kubu kecil)."""
    exclude = exclude or set()
    for team in range(len(config.KUBU_TEAM_NAMES)):
        members = [p for p in room.alive_players() if p.team == team and p.id not in exclude]
        if not members:
            continue
        total = sum(deltas.get(p.id, 0) for p in members)
        room.team_totals[team] = room.team_totals.get(team, 0.0) + total / len(members)
