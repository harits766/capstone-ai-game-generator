"""Test dasar. Pemilik: PM & QA. Tambah test per modul di file test_<modul>.py."""
from core import config
from core.rules import validate_custom_game


def test_key_rules_sane():
    r = config.KEY_RULES
    assert r["min_rules"] < r["max_rules"]
    assert len(config.MECHANICS) == 5


def test_rules_reject_too_few_rules():
    errors = validate_custom_game({"rules": ["a"], "mechanic": config.MECHANICS[0]})
    assert errors


def test_rules_accept_valid_game():
    spec = {"rules": ["a", "b", "c", "d"], "mechanic": config.MECHANICS[0]}
    assert validate_custom_game(spec) == []
