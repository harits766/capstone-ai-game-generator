"""Katalog 5 game library dari Data Engineer (data_engineering/catalog/games_catalog.json).

Hanya membaca file. Tidak mengarang data: bila file tidak ada, hasilnya kosong
dan UI menampilkan statusnya. Tidak boleh import streamlit.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from core import config
from core.contracts import GameCard

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data_engineering" / "catalog" / "games_catalog.json"

# game_id katalog -> mekanik engine. Game yang tidak ada di sini hanya ditampilkan
# dan belum bisa dibuka sebagai room. Kelima game punya mekanik sendiri dengan
# aturan yang sama seperti versi solo Sigmagenk Arena (engine/mechanics/kuis.py,
# tabu.py, frekuensi.py, undercover.py, gelombang.py) dan bank konten bawaan
# (engine/content/, diambil dari bank solo).
PLAYABLE_MECHANIC = {
    "kuis_kilat": "kuis",
    "tabu_kilat": "tabu",
    "satu_frekuensi": "frekuensi",
    "undercover": "undercover",
    "gelombang_pikiran": "gelombang",
}


@dataclass(frozen=True)
class LibraryGame:
    game_id: str
    name: str
    description: str
    how_to_play: tuple[str, ...]
    players_min: int
    players_max: int
    duration_min: int
    default_timers_s: dict[str, int]
    category: str = ""

    @property
    def playable(self) -> bool:
        return self.game_id in PLAYABLE_MECHANIC

    @property
    def mechanic(self) -> str | None:
        return PLAYABLE_MECHANIC.get(self.game_id)

    @property
    def default_seconds(self) -> int:
        """Timer bawaan katalog (nilai pertama default_timers_s), dijepit ke batas sistem."""
        value = next(iter(self.default_timers_s.values()), 20)
        return config.clamp(int(value), config.MIN_SECONDS_PER_ROUND, config.MAX_SECONDS_PER_ROUND)

    @property
    def max_players_capped(self) -> int:
        """Batas pemain katalog dijepit ke batas sistem 2-30."""
        return config.clamp(self.players_max, config.MIN_PLAYERS, config.MAX_PLAYERS)

    @property
    def uses_content_bank(self) -> bool:
        """True bila game butuh kata/pertanyaan khusus dari bank konten, bukan soal materi."""
        return self.mechanic in config.LIBRARY_MECHANICS and self.mechanic != "kuis"

    def to_card(self) -> GameCard:
        if self.mechanic is None:
            raise ValueError(f"{self.name} belum punya mekanik di engine.")
        from engine.mechanics import build_mechanic

        # Aturan room = aturan mekanik engine (itu yang benar-benar dijalankan);
        # cara main katalog tetap tampil di halaman Buat Manual.
        rules = build_mechanic(self.mechanic).rules
        return GameCard(
            game_id=self.game_id,
            title=self.name,
            mechanic=self.mechanic,
            description=self.description,
            rules=rules,
            tags=("library",),
        )


def load_library(path: Path | None = None) -> list[LibraryGame]:
    """Baca katalog. Mengembalikan [] bila file tidak ada atau rusak."""
    target = path or CATALOG_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        games = data["games"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    result: list[LibraryGame] = []
    for g in games:
        try:
            result.append(LibraryGame(
                game_id=g["game_id"],
                name=g["name"],
                description=g.get("description", ""),
                how_to_play=tuple(g.get("how_to_play", ())),
                players_min=int(g["players_min"]),
                players_max=int(g["players_max"]),
                duration_min=int(g.get("duration_min", 0)),
                default_timers_s={k: int(v) for k, v in g.get("default_timers_s", {}).items()},
                category=g.get("category", ""),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return result
