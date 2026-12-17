"""Registry mekanik engine: 5 mekanik umum + 4 mekanik game library."""
from __future__ import annotations

from engine.mechanics.base import BaseMechanic
from engine.mechanics.frekuensi import FrekuensiMechanic
from engine.mechanics.gelombang import GelombangMechanic
from engine.mechanics.kubu import KubuMechanic
from engine.mechanics.quiz import QuizMechanic
from engine.mechanics.sabotage import SabotageMechanic
from engine.mechanics.speed import SpeedMechanic
from engine.mechanics.survival import SurvivalMechanic
from engine.mechanics.tabu import TabuMechanic
from engine.mechanics.undercover import UndercoverMechanic

_REGISTRY: dict[str, type[BaseMechanic]] = {
    m.name: m for m in (QuizMechanic, SurvivalMechanic, KubuMechanic, SabotageMechanic, SpeedMechanic,
                        TabuMechanic, FrekuensiMechanic, UndercoverMechanic, GelombangMechanic)
}


def build_mechanic(name: str) -> BaseMechanic:
    try:
        return _REGISTRY[name]()
    except KeyError:
        raise ValueError(f"Mekanik '{name}' tidak dikenal.") from None


def mechanic_names() -> tuple[str, ...]:
    return tuple(_REGISTRY)


__all__ = ["BaseMechanic", "build_mechanic", "mechanic_names", "QuizMechanic", "SurvivalMechanic",
           "KubuMechanic", "SabotageMechanic", "SpeedMechanic", "TabuMechanic", "FrekuensiMechanic",
           "UndercoverMechanic", "GelombangMechanic"]
