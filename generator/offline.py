"""Cadangan tanpa LLM: dipakai kalau Gemini dan OpenAI dua-duanya gagal atau tidak ada key.

- cloze_questions(): soal isian pilihan ganda dari kalimat dokumen. Kalimat asli
  disimpan di `source`, jadi tetap bisa diaudit dan tidak mengarang fakta.
- template_custom_game(): rancangan game custom dari ide bebas memakai aturan
  mekanik engine.
"""
from __future__ import annotations

import random
import re
from collections import Counter

from core import config
from core.contracts import GameCard, Question, ValidationError
from generator.retrieval import STOPWORDS, top_chunks


def _sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [s.strip() for s in raw if 50 <= len(s.strip()) <= 260]


def _keywords(text: str) -> Counter:
    toks = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\-]{3,}|\d+(?:[.,]\d+)?%?", text)
    return Counter(t for t in toks if t.lower() not in STOPWORDS)


def cloze_questions(text: str, n: int, topic: str = "", seed: int | None = 7) -> list[Question]:
    """Soal 'lengkapi kalimat': satu kata kunci dihilangkan, pengecoh dari kata kunci lain di dokumen."""
    rng = random.Random(seed)
    pool_text = "\n".join(top_chunks(text, topic, k=12))
    vocab = _keywords(text)
    common = [w for w, _ in vocab.most_common(200)]
    out: list[Question] = []
    used: set[str] = set()
    for sent in _sentences(pool_text):
        if len(out) >= n:
            break
        cands = [w for w in _keywords(sent) if w not in used and 2 <= vocab[w] <= 40]
        if not cands:
            continue
        # kata yang paling khas: muncul di dokumen tapi tidak terlalu umum, utamakan angka/nama
        target = sorted(cands, key=lambda w: (not w[0].isdigit(), not w[0].isupper(), -len(w)))[0]
        same_kind = [w for w in common if w != target and w not in sent
                     and w[0].isdigit() == target[0].isdigit()
                     and w[0].isupper() == target[0].isupper()]
        if len(same_kind) < 3:
            same_kind = [w for w in common if w != target and w not in sent]
        if len(same_kind) < 3:
            continue
        distractors = rng.sample(same_kind[:30], 3)
        options = [target, *distractors]
        rng.shuffle(options)
        blank = re.sub(rf"\b{re.escape(target)}\b", "_____", sent, count=1)
        try:
            out.append(Question(
                prompt=f"Lengkapi: {blank}", options=tuple(options),
                answer_index=options.index(target),
                explanation=f"Dari materi: \"{sent}\"", source=sent))
        except ValidationError:
            continue
        used.add(target)
    return out


_MECHANIC_WORDS = {
    "undercover": ("penyusup", "mata-mata", "pengkhianat", "bohong", "rahasia", "undercover", "detektif"),
    "tabu": ("jelasin", "menjelaskan", "tebak kata", "tabu", "terlarang", "charades"),
    "gelombang": ("spektrum", "skala", "slider", "cenayang", "telepati", "posisi"),
    "frekuensi": ("kompak", "sama", "mayoritas", "satu frekuensi", "sehati", "survei"),
    "kuis": ("cepat", "kilat", "balapan", "speed", "rebutan", "kuis"),
    "survival": ("gugur", "bertahan", "eliminasi", "survival", "terakhir"),
    "kubu": ("tim", "kubu", "kelompok", "regu", "lawan"),
}


def template_custom_game(idea: str) -> GameCard:
    """Game custom dari ide bebas tanpa LLM: pilih mekanik dari kata kunci, aturan dari engine."""
    from engine.mechanics import build_mechanic

    low = (idea or "").lower()
    mechanic = next((m for m, ws in _MECHANIC_WORDS.items() if any(w in low for w in ws)), "quiz")
    mech = build_mechanic(mechanic)
    words = re.sub(r"[^\w\s-]", " ", idea or "").split()
    title = " ".join(words[:4]).title()[:40] or "Game Custom"
    rules = [
        f"Host membuka room {title} dan membacakan tema permainan.",
        *mech.rules,
        "Peserta menjawab lewat HP sebelum timer habis.",
    ][: config.CUSTOM_GAME_MAX_RULES]
    while len(rules) < config.CUSTOM_GAME_MIN_RULES:
        rules.append("Skor akhir diumumkan host di papan skor.")
    return GameCard(
        game_id="custom-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:30],
        title=title, mechanic=mechanic,
        description=f"Game custom dari ide host (dirancang tanpa AI, mekanik {mech.label}): {idea.strip()[:160]}",
        rules=tuple(rules), roles=config.CUSTOM_GAME_REQUIRED_ROLES, is_custom=True,
        tags=("custom", "tanpa-llm"),
    )
