"""Validator aturan kunci untuk game custom dan hasil generate AI.

Pemilik: PM & QA
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

from core.config import KEY_RULES, MECHANICS


def validate_custom_game(spec: dict) -> list[str]:
    """Balikin daftar pesan error. List kosong = lolos.

    spec contoh: {"name": str, "mechanic": str, "rules": [str], "roles": [str],
                  "players": int, "rounds": int, "seconds_per_round": int}
    """
    errors: list[str] = []
    n = len(spec.get("rules", []))
    if not KEY_RULES["min_rules"] <= n <= KEY_RULES["max_rules"]:
        errors.append(f"Jumlah aturan harus {KEY_RULES['min_rules']}-{KEY_RULES['max_rules']}, sekarang {n}.")
    if spec.get("mechanic") not in MECHANICS:
        errors.append("Mekanik harus salah satu dari 5 mekanik engine.")
    # TODO(PM & QA): cek peran host+peserta, jumlah pemain, ronde, detik per ronde, total <= 60 menit
    return errors
