"""Mekanik kuis: pilihan ganda, jawaban benar 100 poin."""
from __future__ import annotations

from engine.mechanics.base import BaseMechanic


class QuizMechanic(BaseMechanic):
    name = "quiz"
    label = "Kuis"
    description = "Pilihan ganda. Jawaban benar 100 poin, salah 0."
    confirmed = True
    hint = "Jawab benar untuk 100 poin."
    rules = (
        "Host membacakan soal di layar.",
        "Peserta memilih satu jawaban di HP.",
        "Jawaban benar mendapat 100 poin.",
        "Skor tertinggi setelah ronde terakhir menang.",
    )
