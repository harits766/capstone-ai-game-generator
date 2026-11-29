"""Konfigurasi global dan ATURAN KUNCI (batas komputasi dan desain game).

Pemilik: PM & QA
Semua modul ambil angka batas dari sini. Ubah di satu tempat ini saja.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REAL_DIR = DATA_DIR / "real"
PROCESSED_DIR = DATA_DIR / "processed"
RUNTIME_DIR = DATA_DIR / "runtime"   # di-.gitignore, isinya cuma buat lokal
MODELS_DIR = ROOT / "models"
DOCS_DIR = ROOT / "docs"

# Library
TOP_N = 10                 # game aktif di library
CUSTOM_SLOTS = 1           # slot game custom buatan pengguna
CACHE_TTL_SECONDS = 30 * 60

# Aturan kunci game custom
KEY_RULES = {
    "min_rules": 4,
    "max_rules": 7,
    "required_roles": ("host", "peserta"),
    "min_players": 2,
    "max_players": 30,
    "min_rounds": 3,
    "max_rounds": 15,
    "min_seconds_per_round": 10,
    "max_seconds_per_round": 120,
    "max_session_minutes": 60,
}

# 5 mekanik engine (game custom wajib pakai salah satu)
MECHANICS = ("kuis", "tebak", "voting", "tantangan", "estafet")  # TODO(PM & QA): finalkan namanya

# Batas komputasi
MAX_UPLOAD_MB = 5
MAX_DOC_CHARS = 20_000
MAX_LLM_CALLS_PER_MESSAGE = 6
MAX_TOOL_CALLS_PER_MESSAGE = 8
MAX_OUTPUT_TOKENS = 1_500
LLM_TIMEOUT_SECONDS = 30
MAX_ACTIVE_ROOMS = 20
ROOM_IDLE_HOURS = 2
