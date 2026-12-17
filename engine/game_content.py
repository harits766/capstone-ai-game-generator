"""Bank konten bawaan 4 game library (engine/content/*.json).

Katalog Data Engineer menulis content_source = "bank" untuk Tabu Kilat, Satu
Frekuensi, Undercover, dan Gelombang Pikiran: game ini butuh kata/pertanyaan
khusus, bukan soal dari materi. Kuis Kilat tidak punya bank di sini: soalnya
ditulis host atau dibuat chain GenAI dari dokumen.

Tiap item jadi Question dengan field `secret` untuk peran rahasia (lihat format
di masing-masing file). Tidak boleh import streamlit.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from core.contracts import Question, ValidationError

CONTENT_DIR = Path(__file__).resolve().parent / "content"


def available(game_id: str) -> bool:
    return (CONTENT_DIR / f"{game_id}.json").exists()


def load(game_id: str) -> list[Question]:
    """Semua item bank satu game. [] bila tidak ada bank untuk game itu."""
    path = CONTENT_DIR / f"{game_id}.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        return []
    out: list[Question] = []
    for item in items:
        try:
            out.append(Question(
                prompt=item["prompt"], options=tuple(item["options"]),
                answer_index=int(item["answer_index"]),
                explanation=item.get("explanation", ""),
                source=f"bank konten {game_id}", secret=item.get("secret", ""),
            ))
        except (KeyError, TypeError, ValueError, ValidationError):
            continue
    return out


def sample(game_id: str, n: int, seed: int | None = None) -> list[Question]:
    """n item acak (tanpa pengulangan) dari bank satu game."""
    items = load(game_id)
    rng = random.Random(seed)
    rng.shuffle(items)
    return items[:n]


def to_manual_text(questions: list[Question]) -> str:
    """Format textarea Buat Manual: Soal | opsi... | nomor jawaban | #rahasia."""
    lines = []
    for q in questions:
        line = f"{q.prompt} | {' | '.join(q.options)} | {q.answer_index + 1}"
        if q.secret:
            line += f" | #{q.secret}"
        lines.append(line)
    return "\n".join(lines)
