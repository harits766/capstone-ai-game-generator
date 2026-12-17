"""Konten khusus 4 game library, dibuat LLM sesuai tema acara, dengan cadangan bank konten.

Format tiap game mengikuti engine (lihat engine/content/*.json):
- tabu_kilat       : options = kata rahasia + 3 pengecoh, answer = kata rahasia, secret = kata terlarang
- satu_frekuensi   : pertanyaan pendapat, 4 opsi, tanpa jawaban benar
- undercover       : options = kata warga + kata penyusup + 2 pengecoh, answer = penyusup, secret = kata warga
- gelombang_pikiran: prompt = spektrum, 5 posisi berurutan, answer = target, secret = contoh petunjuk

Hasil LLM divalidasi struktur per game; yang gagal dibuang dan kekurangannya
diisi dari bank konten engine (engine.game_content). Tidak boleh import streamlit.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from core import config
from core.contracts import Question, ValidationError
from core.llm.client import LLMRouter, LLMUnavailable
from generator.retrieval import top_chunks

GAMES = ("tabu_kilat", "satu_frekuensi", "undercover", "gelombang_pikiran")


class ItemLLM(BaseModel):
    prompt: str = Field(description="Teks soal / spektrum")
    options: list[str] = Field(description="Pilihan sesuai format game")
    answer_index: int = Field(description="Indeks jawaban sesuai format game")
    secret: str = Field(default="", description="Info rahasia sesuai format game")


class ItemBatch(BaseModel):
    items: list[ItemLLM]


INSTRUCTIONS = {
    "tabu_kilat": ("Buat kata-kata untuk game Tabu. prompt selalu 'Tebak kata yang dijelaskan pemandu'. "
                   "options = 4 kata benda pendek (1 kata rahasia + 3 pengecoh sekategori), answer_index = "
                   "kata rahasia, secret = 4 kata terlarang dipisah koma yang paling memudahkan tebakan."),
    "satu_frekuensi": ("Buat pertanyaan pendapat ringan untuk game 'samakan jawaban dengan mayoritas'. "
                       "options = 4 jawaban populer yang sama-sama masuk akal, answer_index = 0, secret kosong."),
    "undercover": ("Buat pasangan kata untuk game Undercover. options = 4 kata: kata warga, kata penyusup "
                   "(mirip tapi beda), 2 pengecoh sekategori. answer_index = indeks kata PENYUSUP, "
                   "secret = kata WARGA persis seperti di options."),
    "gelombang_pikiran": ("Buat spektrum untuk game tebak posisi. prompt = 'Ujung kiri ↔ Ujung kanan', "
                          "options = 5 posisi berurutan dari kiri ke kanan, answer_index = posisi target, "
                          "secret = contoh petunjuk singkat (benda/situasi nyata) yang pas di posisi target."),
}


def valid_item(game_id: str, q: Question) -> bool:
    if game_id == "tabu_kilat":
        return len(q.options) == 4 and bool(q.secret.strip())
    if game_id == "satu_frekuensi":
        return len(q.options) >= 3
    if game_id == "undercover":
        return len(q.options) == 4 and q.secret in q.options and q.secret != q.answer
    if game_id == "gelombang_pikiran":
        return len(q.options) == 5
    return False


class GameContentChain:
    def __init__(self, router: LLMRouter):
        self.router = router
        self.last_report: dict = {}

    def generate(self, game_id: str, n: int, topic: str = "", text: str = "") -> list[Question]:
        from engine import game_content as bank

        n = config.clamp(int(n), config.MIN_ROUNDS, config.MAX_ROUNDS)
        out: list[Question] = []
        report = {"game": game_id, "llm": 0, "bank": 0, "model": ""}
        if game_id in INSTRUCTIONS and self.router.specs():
            try:
                out = self._llm(game_id, n, topic, text)
                report.update(llm=len(out), model=self.router.last_model)
            except LLMUnavailable as exc:
                report["error"] = str(exc)
        if len(out) < n:
            have = {q.prompt + "|".join(q.options) for q in out}
            extra = [q for q in bank.sample(game_id, n) if q.prompt + "|".join(q.options) not in have]
            out += extra[: n - len(out)]
            report["bank"] = len(out) - report["llm"]
        self.last_report = report
        return out[:n]

    def _llm(self, game_id: str, n: int, topic: str, text: str) -> list[Question]:
        material = "\n".join(top_chunks(text, topic, k=3))[:3000] if text else ""
        prompt = (f"{INSTRUCTIONS[game_id]}\nBuat {n + 2} item. Tema acara: {topic or 'umum'}. "
                  "Konten harus sopan dan cocok untuk acara komunitas/kampus/pengajian di Indonesia."
                  + (f"\nBoleh ambil kata dari materi ini:\n{material}" if material else ""))
        batch = self.router.structured(ItemBatch, "Kamu perancang konten party game berbahasa Indonesia.",
                                       prompt, temperature=0.8)
        out = []
        for it in batch.items:
            try:
                q = Question(prompt=it.prompt.strip(), options=tuple(o.strip() for o in it.options),
                             answer_index=int(it.answer_index), source=f"LLM ({game_id})",
                             secret=it.secret.strip())
            except (ValidationError, ValueError):
                continue
            if valid_item(game_id, q):
                out.append(q)
        return out[:n]
