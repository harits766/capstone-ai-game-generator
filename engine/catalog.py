"""Kartu game dari mekanik engine sendiri (milik bagian App Developer).

Ini BUKAN katalog library 5 game (lihat engine/library.py) dan bukan hasil ranking ML. Isinya hanya
mekanik yang benar-benar sudah jalan di engine, supaya host tetap bisa membuka
room untuk menguji mesin permainan sebelum katalog dan ranking tersedia.

Tidak boleh import streamlit.
"""
from __future__ import annotations

from core import config
from core.contracts import GameCard
from engine.mechanics import build_mechanic


def mechanic_card(name: str, title: str = "") -> GameCard:
    """Satu GameCard dari mekanik engine, tanpa skor dan tanpa data tren."""
    mechanic = build_mechanic(name)
    tags = ("engine",) if mechanic.confirmed else ("engine", "belum-dikonfirmasi-pm")
    return GameCard(
        game_id=f"engine-{name}",
        title=title.strip() or mechanic.label,
        mechanic=name,
        description=mechanic.description,
        rules=mechanic.rules,
        roles=config.CUSTOM_GAME_REQUIRED_ROLES,
        score=0.0,
        trend_delta=0.0,
        is_custom=False,
        tags=tags,
    )


def engine_cards(include_unconfirmed: bool = True) -> list[GameCard]:
    """Mekanik engine yang bisa dimainkan; yang belum dikonfirmasi PM di akhir."""
    confirmed = [n for n in config.MECHANICS if n not in config.ASSUMED_MECHANICS]
    names = confirmed + (list(config.ASSUMED_MECHANICS) if include_unconfirmed else [])
    return [mechanic_card(name) for name in names]


def is_confirmed(mechanic: str) -> bool:
    return mechanic not in config.ASSUMED_MECHANICS


def mechanic_rules(mechanic: str) -> tuple[str, ...]:
    return build_mechanic(mechanic).rules


def mechanic_hint(mechanic: str) -> str:
    return build_mechanic(mechanic).hint


def min_players(mechanic: str) -> int:
    return max(config.MIN_PLAYERS, build_mechanic(mechanic).min_players)
