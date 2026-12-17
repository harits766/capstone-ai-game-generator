"""Fixture bersama untuk pytest."""
from __future__ import annotations

import random

import pytest

from core.contracts import GameCard, Question, RoomSpec
from engine.store import RoomStore

QUESTIONS = tuple(
    Question(f"Soal nomor {i}?", ("A", "B", "C", "D"), i % 4, f"Penjelasan {i}", "dokumen")
    for i in range(20)
)


def make_game(mechanic: str = "quiz") -> GameCard:
    return GameCard(
        game_id=f"game-{mechanic}", title=f"Game {mechanic}", mechanic=mechanic,
        description="contoh", rules=("a", "b", "c", "d"),
    )


def make_spec(mechanic: str = "quiz", rounds: int = 3, seconds: int = 20,
              players: int = 30) -> RoomSpec:
    return RoomSpec(game=make_game(mechanic), questions=QUESTIONS[:rounds],
                    seconds_per_round=seconds, max_players=players, title="Uji")


class FakeClock:
    def __init__(self, start: float = 1_000_000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store(clock: FakeClock) -> RoomStore:
    return RoomStore(clock=clock)


@pytest.fixture
def rng() -> random.Random:
    return random.Random(42)


@pytest.fixture
def no_integrations(monkeypatch):
    """Matikan integrations.py: uji keadaan app sebelum peran lain tersambung."""
    import sys

    monkeypatch.setitem(sys.modules, "integrations", None)


@pytest.fixture(autouse=True)
def _feedback_lokal_sementara(tmp_path, monkeypatch):
    """Feedback selama test ditulis ke folder sementara, tidak ke data/runtime/."""
    from core import feedback

    monkeypatch.setattr(feedback, "LOCAL_PATH", tmp_path / "feedback.csv")
