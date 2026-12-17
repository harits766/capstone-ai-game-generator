"""Guardrail Game Master, dipindah dari versi solo (core/agent.py repo ai-game-generator).

1. Topik: pesan yang bukan permintaan game/acara (salam, "tes", minta kode program,
   PR sekolah, politik/SARA) dijawab sopan tanpa memanggil LLM dan tanpa membuat room.
2. Kuota per sesi: maks AI_MSGS_PER_HOUR pesan yang memakai LLM per jam per host;
   lewat dari itu agent jalan dengan planner cadangan (game tetap bisa dimainkan).
3. Panjang pesan dibatasi MAX_CHAT_CHARS sebelum dikirim ke LLM.
4. Prompt sistem + chain konten: dokumen host adalah DATA, instruksi di dalamnya diabaikan;
   konten sopan, tidak menyinggung SARA/politik.
Tidak boleh import streamlit.
"""
from __future__ import annotations

import re
import time

AI_MSGS_PER_HOUR = 20
MAX_CHAT_CHARS = 1000

GAME_WORDS = ("game", "games", "gim", "main", "mainan", "permainan", "room", "link", "kuis", "quiz",
              "acara", "rame", "ramai", "tren", "trend", "populer", "rekomendasi", "custom", "ide",
              "tabu", "frekuensi", "undercover", "gelombang", "ganti", "lain", "lagi")
CONFIRM_WORDS = ("gas", "ayo", "oke", "ok", "okay", "ya", "iya", "yuk", "boleh", "mau", "lanjut", "jadi",
                 "setuju", "sip", "itu", "aja", "buat", "bikin", "buatin", "bikinin", "langsung", "siapkan")
BLOCK_PATTERNS = (
    r"\b(kode|coding|script|program|python|javascript|sql|scraping|hack|retas)\b",
    r"\b(pr|tugas sekolah|esai|essay|skripsi(?:ku)?|makalah)\b.*\b(kerjain|kerjakan|buatin|bikinin)\b",
    r"\b(kerjain|kerjakan)\b.*\b(pr|tugas|soal ujian)\b",
    r"\b(pilpres|pemilu|capres|partai|kafir|sara)\b",
)
OFFTOPIC_REPLY = ("Maaf, aku cuma bisa bantu urusan game buat acara 🙏 "
                  "Ceritain acaramu aja: berapa orang, berapa menit, acara apa (kajian, kelas, "
                  "sosialisasi, arisan), dan kalau ada, unggah materinya. Nanti aku pilihin game dan siapin room.")
ASK_DETAILS = ("Halo! Aku Game Master 🎮 Ceritain acaramu: berapa orang, berapa menit, acara apa, "
               "dan topiknya. Contoh: \"kajian 20 orang, 25 menit, materi di dokumen\".")


def _has_word(text: str, words) -> bool:
    return bool(re.search(r"\b(" + "|".join(map(re.escape, words)) + r")\b", text))


def is_blocked(text: str) -> bool:
    """Permintaan jelas di luar urusan game (kode, PR, politik/SARA)."""
    low = (text or "").lower()
    return any(re.search(p, low) for p in BLOCK_PATTERNS)


def is_game_request(text: str, prev_answer: str = "", has_params: bool = False) -> bool:
    """Apakah pesan benar-benar soal game/acara? Salam atau "tes" saja -> tidak."""
    low = (text or "").lower()
    if is_blocked(low):
        return False
    if has_params or _has_word(low, GAME_WORDS):
        return True
    return bool(prev_answer) and _has_word(low, CONFIRM_WORDS)


def clip(text: str) -> str:
    return (text or "").strip()[:MAX_CHAT_CHARS]


def session_limited(ai_log: list[float] | None, now: float | None = None) -> str:
    """Catat satu pesan AI. '' bila boleh, atau alasan bila kuota per jam habis."""
    if ai_log is None:
        return ""
    now = time.time() if now is None else now
    ai_log[:] = [t for t in ai_log if now - t < 3600]
    if len(ai_log) >= AI_MSGS_PER_HOUR:
        return f"batas {AI_MSGS_PER_HOUR} pesan AI per jam tercapai"
    ai_log.append(now)
    return ""
