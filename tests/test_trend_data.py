"""Tes data tren (trend_panel.csv) untuk 5 game library."""
from __future__ import annotations

from engine import trend_data


def test_deret_mingguan_hanya_5_game_library():
    series = trend_data.weekly_series("wiki_views")
    assert set(series) == {"Kuis Kilat", "Tabu Kilat", "Satu Frekuensi",
                           "Undercover", "Gelombang Pikiran"}
    for points in series.values():
        weeks = [w for w, _ in points]
        assert weeks == sorted(weeks) and len(weeks) > 50


def test_metrik_tidak_dikenal_ditolak():
    import pytest
    with pytest.raises(ValueError):
        trend_data.weekly_series("ngarang")


def test_ringkasan_minggu_terakhir_punya_perubahan_wikipedia():
    rows = trend_data.latest_summary()
    assert [r.game_id for r in rows][0] == "kuis_kilat"
    assert all(r.wiki_views >= 0 for r in rows)


def test_file_tidak_ada_mengembalikan_kosong(tmp_path):
    missing = tmp_path / "tidak_ada.csv"
    assert not trend_data.available(missing)
    assert trend_data.weekly_series("gtrends", missing) == {}
    assert trend_data.latest_summary(missing) == []
