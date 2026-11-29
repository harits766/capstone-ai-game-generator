"""Library Top-10 + 1 slot game custom, dengan cache TTL.

Pemilik: PM & QA (library, slot, cache) + ML Engineer (rumus skor)
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

from core.config import TOP_N, CUSTOM_SLOTS, CACHE_TTL_SECONDS  # noqa: F401


def rank_library(event_profile: dict | None = None) -> list[dict]:
    """Top-10 game + slot custom, disesuaikan jenis acara."""
    raise NotImplementedError("TODO")
