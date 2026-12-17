"""Bank konten bawaan 5 game library (engine/content/*.json), diambil dari bank solo.

Isi bank sama dengan repo solo (web/js/data.js Sigmagenk Arena): 32 soal kuis,
40 kartu tabu, 28 pertanyaan Satu Frekuensi, 25 pasang kata Undercover, 20
spektrum Gelombang Pikiran. Kuis Kilat biasanya memakai soal dari materi host
(chain GenAI); bank kuis jadi cadangan.

Tiap item jadi Question (lihat format di masing-masing file). Host juga bisa
menulis konten sendiri dengan format satu baris per item (LINE_FORMAT).
Tidak boleh import streamlit.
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


# Format satu baris per item untuk konten tulisan host (halaman Buat Manual).
LINE_FORMAT = {
    "tabu": "Kata rahasia | terlarang 1 | terlarang 2 | terlarang 3 | terlarang 4",
    "frekuensi": "Pertanyaan jawaban bebas (satu per baris)",
    "undercover": "Kata A | Kata B (mirip tapi beda; engine mengundi mana kata warga)",
    "gelombang": "Kutub kiri | Kutub kanan",
}
_OPEN_OPTIONS = ("jawaban bebas", "diketik di HP")


def to_lines(mechanic: str, questions: list[Question]) -> str:
    """Konten -> teks satu baris per item sesuai LINE_FORMAT (kuis: format soal biasa)."""
    if mechanic not in LINE_FORMAT:
        return to_manual_text(questions)
    lines = []
    for q in questions:
        if mechanic == "tabu":
            lines.append(" | ".join((q.prompt, *q.options)))
        elif mechanic == "frekuensi":
            lines.append(q.prompt)
        else:
            lines.append(f"{q.options[0]} | {q.options[1]}")
    return "\n".join(lines)


def parse_lines(mechanic: str, raw: str) -> tuple[list[Question], list[str]]:
    """Kebalikan to_lines. Mengembalikan (item valid, daftar error)."""
    out: list[Question] = []
    errors: list[str] = []
    for lineno, line in enumerate((raw or "").splitlines(), start=1):
        parts = [p.strip() for p in line.split("|") if p.strip()]
        if not parts:
            continue
        try:
            if mechanic == "tabu":
                if len(parts) < 3:
                    raise ValidationError("tulis kata rahasia lalu minimal 2 kata terlarang.")
                out.append(Question(parts[0], tuple(parts[1:7]), 0, source="ditulis host"))
            elif mechanic == "frekuensi":
                out.append(Question(" ".join(parts), _OPEN_OPTIONS, 0, source="ditulis host"))
            else:
                if len(parts) != 2:
                    raise ValidationError("tulis tepat 2 kata/kutub dipisah |.")
                prompt = "Undercover" if mechanic == "undercover" else f"{parts[0]} ↔ {parts[1]}"
                out.append(Question(prompt, (parts[0], parts[1]), 1 if mechanic == "undercover" else 0,
                                    source="ditulis host"))
        except ValidationError as exc:
            errors.append(f"Baris {lineno}: {exc}")
    return out, errors
