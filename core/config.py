"""Batas sistem AI Game Generator: satu sumber konstanta.

Semua angka berasal dari Project Plan Capstone DSGA, Bagian 2 (batas sistem),
kecuali yang ditandai ASUMSI (durasi fase pendukung dan interval polling).
Modul ini tidak boleh import streamlit.
"""
from __future__ import annotations

# --- Sesi permainan (Project Plan, Bagian 2) ---
MIN_PLAYERS = 2
MAX_PLAYERS = 30
MIN_ROUNDS = 3
MAX_ROUNDS = 15
MIN_SECONDS_PER_ROUND = 10
MAX_SECONDS_PER_ROUND = 120
MAX_SESSION_SECONDS = 60 * 60  # total maksimal 60 menit

# --- Dokumen materi ---
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_DOCUMENT_CHARS = 20_000

# --- Cache dan room ---
QUESTION_CACHE_TTL_SECONDS = 30 * 60  # soal di-cache 30 menit
ROOM_IDLE_TTL_SECONDS = 2 * 60 * 60  # room idle > 2 jam dihapus
MAX_ACTIVE_ROOMS = 20

# --- Game custom (aturan kunci) ---
CUSTOM_GAME_MIN_RULES = 4
CUSTOM_GAME_MAX_RULES = 7
CUSTOM_GAME_REQUIRED_ROLES = ("host", "peserta")
LIBRARY_SIZE = 5  # 5 game library (data_engineering/catalog) + 1 slot custom
CUSTOM_SLOTS = 1

# --- Mekanik engine ---
# quiz, survival, kubu disebut di dokumen. sabotage dan speed adalah ASUMSI
# (dokumen menyebut "5 mekanik" tanpa menamai dua sisanya).
MECHANICS = ("quiz", "survival", "kubu", "sabotage", "speed")
ASSUMED_MECHANICS = ("sabotage", "speed")
# Mekanik khusus 4 game library selain Kuis Kilat (games_catalog.json). Semuanya
# tetap memakai alur ronde pilihan ganda engine, plus peran rahasia per ronde.
# Tidak dipakai untuk slot custom (custom wajib salah satu dari 5 mekanik di atas).
LIBRARY_MECHANICS = ("tabu", "frekuensi", "undercover", "gelombang")
ALL_MECHANICS = MECHANICS + LIBRARY_MECHANICS
KUBU_TEAM_NAMES = ("Kubu Merah", "Kubu Biru")

# --- Durasi fase pendukung (ASUMSI, bisa dilewati host) ---
BRIEF_SECONDS = 15
QUESTION_READ_SECONDS = 3
REVEAL_SECONDS = 6
SCORE_SECONDS = 6

# --- Sinkronisasi UI (ASUMSI) ---
POLL_SECONDS = 1.0

# --- Skor ---
POINTS_CORRECT = 100
POINTS_SURVIVE = 100
SPEED_BASE_POINTS = 50
SPEED_MAX_BONUS = 50
SPEED_FIRST_BONUS = 25
SABOTEUR_POINTS = 150
GUIDE_POINTS_PER_HIT = 20  # pemandu (Tabu Kilat, Gelombang Pikiran) per penebak benar
GUIDE_MAX_POINTS = 150
NEAR_MISS_POINTS = 50  # Gelombang Pikiran: meleset satu pita
UNDERCOVER_POINTS = 150  # penyusup Undercover lolos (mayoritas warga salah tebak)

ROOM_CODE_LENGTH = 5
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # tanpa I, O, 0, 1
MAX_NAME_LENGTH = 20


def round_overhead_seconds() -> int:
    """Waktu fase non-jawaban per ronde (baca soal, reveal, skor)."""
    return QUESTION_READ_SECONDS + REVEAL_SECONDS + SCORE_SECONDS


def estimate_session_seconds(rounds: int, seconds_per_round: int) -> int:
    """Perkiraan durasi sesi bila semua fase berjalan dengan timer penuh."""
    return BRIEF_SECONDS + rounds * (seconds_per_round + round_overhead_seconds())


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def rounds_for_duration(minutes: int, seconds_per_round: int) -> int:
    """Jumlah ronde yang muat di durasi acara, dijepit ke 3..15."""
    usable = max(0, min(minutes * 60, MAX_SESSION_SECONDS) - BRIEF_SECONDS)
    per_round = seconds_per_round + round_overhead_seconds()
    return clamp(usable // per_round, MIN_ROUNDS, MAX_ROUNDS)
