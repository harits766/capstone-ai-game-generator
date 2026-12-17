"""Helper membentuk RoomSpec dari pilihan host."""
from __future__ import annotations

import json
from pathlib import Path

from core import config
from core.contracts import GameCard, Question, RoomSpec, ValidationError


def default_seconds(minutes: int) -> int:
    return config.clamp(20 if minutes >= 12 else 15, config.MIN_SECONDS_PER_ROUND,
                        config.MAX_SECONDS_PER_ROUND)


def build_spec(game: GameCard, questions: list[Question], seconds: int, max_players: int,
               title: str = "", profile: dict | None = None) -> RoomSpec:
    if len(questions) < config.MIN_ROUNDS:
        raise ValidationError(
            f"Butuh minimal {config.MIN_ROUNDS} soal untuk membuka room (sekarang {len(questions)})."
        )
    spec = RoomSpec(
        game=game,
        questions=tuple(questions[: config.MAX_ROUNDS]),
        seconds_per_round=config.clamp(seconds, config.MIN_SECONDS_PER_ROUND,
                                       config.MAX_SECONDS_PER_ROUND),
        max_players=config.clamp(max_players, config.MIN_PLAYERS, config.MAX_PLAYERS),
        title=title or game.title,
        event_profile=profile or {},
    )
    spec.validate()
    return spec


def parse_manual_questions(raw: str) -> tuple[list[Question], list[str]]:
    """Format satu baris: Soal? | opsi A | opsi B | opsi C | opsi D | nomor jawaban (1-4).

    Kolom tambahan opsional di akhir yang diawali # adalah info rahasia untuk peran
    khusus (kata terlarang Tabu Kilat, kata warga Undercover, contoh petunjuk
    Gelombang Pikiran): `... | 2 | #sholat, kubah, imam`.
    Baris kosong diabaikan. Mengembalikan (soal valid, daftar error).
    """
    questions: list[Question] = []
    errors: list[str] = []
    for lineno, line in enumerate(raw.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split("|")]
        secret = ""
        if parts and parts[-1].startswith("#"):
            secret = parts.pop()[1:].strip()
        if len(parts) < 4:
            errors.append(f"Baris {lineno}: format kurang, pisahkan dengan |.")
            continue
        prompt, options, answer = parts[0], tuple(parts[1:-1]), parts[-1]
        try:
            answer_index = int(answer) - 1
        except ValueError:
            errors.append(f"Baris {lineno}: kolom terakhir harus nomor jawaban (1-4).")
            continue
        if not prompt:
            errors.append(f"Baris {lineno}: soal kosong.")
            continue
        try:
            questions.append(Question(prompt, options, answer_index, source="ditulis host",
                                      secret=secret))
        except ValidationError as exc:
            errors.append(f"Baris {lineno}: {exc}")
    return questions, errors


SAMPLE_QUESTIONS_PATH = Path(__file__).resolve().parent.parent / "data_dummy" / "sample_questions.json"


def sample_questions_text() -> str:
    """Soal DUMMY (data_dummy/sample_questions.json) dalam format textarea Buat Manual.

    Hanya untuk demo/tes alur. Soal asli datang dari chain GenAI.
    """
    try:
        items = json.loads(SAMPLE_QUESTIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    lines = []
    for item in items:
        opts = " | ".join(item["options"])
        lines.append(f"{item['prompt']} | {opts} | {int(item['answer_index']) + 1}")
    return "\n".join(lines)
