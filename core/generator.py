"""Chain pembuat soal dari dokumen + chain desainer game custom.

Pemilik: GenAI Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

def generate_questions(doc_text: str, mechanic: str, n: int) -> list[dict]:
    raise NotImplementedError("TODO(GenAI Engineer): retrieval + output terstruktur, cache 30 menit")


def design_custom_game(idea: str) -> dict:
    raise NotImplementedError("TODO(GenAI Engineer): wajib lolos core.rules.validate_custom_game")
