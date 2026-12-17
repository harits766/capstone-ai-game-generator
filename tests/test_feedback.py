"""Feedback pengguna -> penyimpanan, ranking ML, dan alert admin."""
from __future__ import annotations

import base64
import json

import pandas as pd
import pytest

from core.feedback import Feedback, FeedbackStore, clean_comment, merge_csv
from models import feedback as mfb
from models import monitoring


def _fb(game="kuis_kilat", tepat=5, seru=5, lagi=True, rank=1, custom=False, **kw):
    return Feedback(room_code="ABCDE", game_id=game, game_title=game.replace("_", " ").title(),
                    mechanic="kuis", role=kw.pop("role", "peserta"), tepat=tepat, seru=seru, main_lagi=lagi,
                    rec_rank=rank, is_custom=custom, **kw)


def test_feedback_validasi_dan_komentar_aman():
    with pytest.raises(ValueError):
        _fb(tepat=6)
    with pytest.raises(ValueError):
        _fb(role="admin")
    assert clean_comment("seru <b>banget</b> cek https://spam.com\nya") == "seru banget cek [link dihapus] ya"
    assert len(clean_comment("a" * 999)) == 300


def test_simpan_lokal_dan_baca_frame(tmp_path):
    store = FeedbackStore({}, path=tmp_path / "f.csv")
    store.add(_fb(komentar="mantap, jalan lancar"))
    store.add(_fb(game="undercover", tepat=2, seru=3, lagi=False))
    df = store.frame()
    assert len(df) == 2 and df["tepat"].tolist() == [5, 2] and df["main_lagi"].tolist() == [1, 0]
    assert store.backend.startswith("lokal")


def test_merge_csv_tanpa_duplikat():
    a, b = _fb(), _fb(game="undercover")
    one = merge_csv(None, "\n".join([",".join(a.row().keys()), ",".join(a.row().values())]) + "\n")
    both = merge_csv(one, merge_csv(None, "\n".join([",".join(b.row().keys()), ",".join(b.row().values())])))
    assert both.count(a.feedback_id) == 1 and both.count(b.feedback_id) == 1


class _Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data or {}

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class _FakeGitHub:
    """GitHub palsu: branch data sudah ada, file feedback.csv disimpan di memori."""

    def __init__(self):
        self.content, self.sha, self.puts = None, None, 0

    def get(self, url, params=None, headers=None, timeout=None):
        if url.endswith("/contents/feedback.csv"):
            if self.content is None:
                return _Resp(404)
            return _Resp(200, {"content": base64.b64encode(self.content.encode()).decode(), "sha": self.sha})
        return _Resp(200, {})

    def put(self, url, headers=None, json=None, timeout=None):
        assert json["branch"] == "data" and headers["Authorization"].startswith("Bearer ")
        self.content, self.sha, self.puts = base64.b64decode(json["content"]).decode(), "s2", self.puts + 1
        return _Resp(201)

    def post(self, *a, **k):
        return _Resp(201)


def test_sinkron_ke_branch_data_github_dan_tarik_ulang(tmp_path):
    gh = _FakeGitHub()
    store = FeedbackStore({"GITHUB_TOKEN": "t"}, path=tmp_path / "a.csv", http=gh)
    store.schedule_sync = lambda: None  # test memanggil push langsung
    store.add(_fb(komentar="seru"))
    assert store.push() and gh.puts == 1 and "seru" in gh.content
    # app reboot: file lokal kosong, isi ditarik dari GitHub
    fresh = FeedbackStore({"GITHUB_TOKEN": "t"}, path=tmp_path / "b.csv", http=gh)
    assert len(fresh.rows()) == 1 and fresh.backend.startswith("GitHub")


def test_bobot_feedback_naik_pelan():
    assert mfb.weight(0) == 0 and mfb.weight(2) < 0.02 and mfb.weight(20) == 0.1 and mfb.weight(10_000) < 0.2


def test_ringkasan_dan_campur_skor():
    df = pd.DataFrame([_fb(tepat=5, seru=5).row() for _ in range(20)] +
                      [_fb(game="undercover", tepat=1, seru=1, lagi=False).row() for _ in range(20)])
    for c in ("tepat", "seru", "main_lagi", "rec_rank", "is_custom", "players"):
        df[c] = df[c].astype(int)
    s = mfb.per_game(df)
    assert s["kuis_kilat"]["kepuasan"] == 1.0 and s["undercover"]["kepuasan"] == 0.0
    assert mfb.blend(0.5, s["kuis_kilat"]) == 0.55 and mfb.blend(0.5, s["undercover"]) == 0.45
    assert mfb.blend(0.5, None) == 0.5


def test_feedback_menggeser_ranking_ml():
    from models.ranker import LibraryRanker, artifacts_ready

    if not artifacts_ready():
        pytest.skip("artefak model belum ada")
    ranker = LibraryRanker()
    before = {it["game_id"]: it["score"] for it in ranker.rank()}
    last = min(before, key=before.get)
    rows = [_fb(game=last, tepat=5, seru=5).row() for _ in range(200)]
    df = pd.DataFrame(rows)
    for c in ("tepat", "seru", "main_lagi", "rec_rank", "is_custom", "players"):
        df[c] = df[c].astype(int)
    ranker.feedback_source = lambda: df
    after = {it["game_id"]: it for it in ranker.rank()}
    assert after[last]["score"] > before[last] and after[last]["feedback"]["n"] == 200
    ranker.feedback_source = lambda: (_ for _ in ()).throw(RuntimeError("rusak"))
    assert {it["game_id"]: it["score"] for it in ranker.rank()} == before  # feedback rusak: skor model saja


def _frame(items):
    df = pd.DataFrame([f.row() for f in items])
    for c in ("tepat", "seru", "main_lagi", "rec_rank", "is_custom", "players"):
        df[c] = df[c].astype(int)
    return df


def test_alert_akurasi_rendah_game_kurang_seru_dan_saran_game_baru():
    items = ([_fb(game="undercover", tepat=2, seru=2, lagi=False, rank=1) for _ in range(6)] +
             [_fb(game="tabu_kilat", tepat=2, seru=3, lagi=False, rank=2) for _ in range(6)])
    res = monitoring.evaluate(_frame(items), report={}, panel=pd.DataFrame())
    titles = [a.judul for a in res["alerts"]]
    assert "Rekomendasi sering dianggap kurang tepat" in titles
    assert "Game Top-3 ML kurang tepat menurut pengguna" in titles
    assert any("kurang seru" in t for t in titles) and "Saran: tambah game library baru" in titles
    assert res["alerts"][0].level == "merah" and res["metrics"]["akurasi_rekomendasi"] == 0.0


def test_tanpa_alert_feedback_bila_bagus_dan_info_bila_sedikit():
    good = monitoring.evaluate(_frame([_fb() for _ in range(12)]), report={}, panel=pd.DataFrame())
    assert not [a for a in good["alerts"] if a.level != "info"]
    few = monitoring.evaluate(_frame([_fb(tepat=1)]), report={}, panel=pd.DataFrame())
    assert [a.judul for a in few["alerts"]] == ["Feedback belum cukup"]


def test_alert_model_dari_report():
    report = {"trend_model": {"precision_at_3": 0.4}, "details": {"trend_test_mae_gain_vs_naive": -0.02},
              "appeal_model": {"ROC-AUC": 0.6}}
    titles = [a.judul for a in monitoring.evaluate(None, report=report, panel=pd.DataFrame())["alerts"]]
    assert "Precision@3 model tren di bawah ambang" in titles
    assert "Model tren tidak mengalahkan baseline naif" in titles and "Model daya tarik lemah" in titles


def test_data_drift_model_drift_dan_data_basi_dari_data_asli():
    from models import trend

    panel = trend.load_panel()
    res = monitoring.evaluate(None, panel=panel, today=pd.Timestamp("2027-02-01"))
    m = res["metrics"]
    assert set(m["data_drift"]) == {"wiki_log", "gtrends"} and m["data_drift"]["wiki_log"]["max"] >= 0
    assert m["model_drift"] is None or m["model_drift"]["ratio"] > 0
    assert any(a.judul == "Data tren sudah basi" for a in res["alerts"])


def test_data_drift_terdeteksi_bila_data_baru_bergeser():
    weeks = pd.date_range("2025-01-06", periods=30, freq="7D")
    rows = []
    for i, w in enumerate(weeks):
        rows.append({"game_id": "a", "role": "library", "week_start": w, "split": "train" if i < 22 else "test",
                     "wiki_log": (5.0 + (i % 2) * 0.1) if i < 22 else 9.0, "gtrends": 1.0})
    drift = monitoring.data_drift(pd.DataFrame(rows))
    assert drift["wiki_log"]["max"] > monitoring.THRESHOLDS["smd_data_drift"]["max"]
    assert drift["gtrends"]["max"] == 0.0


def test_add_langsung_kirim_dan_admin_tarik_ulang(tmp_path):
    gh = _FakeGitHub()
    host = FeedbackStore({"GITHUB_TOKEN": "t"}, path=tmp_path / "host.csv", http=gh)
    admin = FeedbackStore({"GITHUB_TOKEN": "t"}, path=tmp_path / "admin.csv", http=gh)
    assert admin.rows(max_age=30) == []          # admin sudah nyala sebelum ada feedback
    assert host.add(_fb(komentar="satu")) == "github"
    assert len(admin.rows(max_age=30)) == 0       # belum 30 dtk: pakai salinan lokal
    admin.status["last_pull"] -= 31
    assert len(admin.rows(max_age=30)) == 1       # tarik ulang -> feedback baru terlihat
    host.add(_fb(komentar="dua"))
    admin.refresh(0)
    assert len(admin.rows()) == 2


def test_add_tanpa_token_dan_github_gagal(tmp_path, monkeypatch):
    assert FeedbackStore({}, path=tmp_path / "a.csv").add(_fb()) == "lokal"

    class _Down(_FakeGitHub):
        def put(self, *a, **k):
            return _Resp(500)

    store = FeedbackStore({"GITHUB_TOKEN": "t"}, path=tmp_path / "b.csv", http=_Down())
    store.schedule_sync = lambda: None
    import core.feedback as cf
    monkeypatch.setattr(cf.time, "sleep", lambda s: None)
    assert store.add(_fb()) == "antre" and store.status["last_error"]


# ---------------------------------------------------------- retrain dari feedback (models.feedback.train)
def _fb_rows(game_id: str, n: int, tepat: int, seru: int, lagi: int) -> list[dict]:
    return [{"game_id": game_id, "game_title": game_id, "tepat": tepat, "seru": seru, "main_lagi": lagi}
            for _ in range(n)]


def test_retrain_feedback_butuh_sampel_minimal():
    import pandas as pd
    from models import feedback as mfb

    scores = {"kuis_kilat": 0.6, "undercover": 0.5, "tabu_kilat": 0.4}
    few = pd.DataFrame(_fb_rows("kuis_kilat", 4, 5, 5, 1))
    out = mfb.train(few, scores)
    assert out["status"].startswith("belum aktif") and out["per_game"] == {}
    # 9 feedback untuk 1 game + 2 game cuma 1 feedback: yang < MIN_PER_GAME tidak dipakai
    df = pd.DataFrame(_fb_rows("kuis_kilat", 9, 5, 5, 1) + _fb_rows("undercover", 1, 1, 1, 0)
                      + _fb_rows("tabu_kilat", 1, 1, 1, 0) + _fb_rows("game_lain", 20, 1, 1, 0))
    out = mfb.train(df, scores)
    assert out["status"] == "aktif" and out["n_total"] == 11  # game di luar library diabaikan
    assert set(out["per_game"]) == {"kuis_kilat"}


def test_retrain_feedback_shrinkage_dan_spearman():
    import pandas as pd
    from models import feedback as mfb

    scores = {"kuis_kilat": 0.7, "undercover": 0.5, "tabu_kilat": 0.3}
    df = pd.DataFrame(_fb_rows("kuis_kilat", 6, 5, 5, 1) + _fb_rows("undercover", 6, 3, 3, 1)
                      + _fb_rows("tabu_kilat", 6, 1, 1, 0))
    out = mfb.train(df, scores)
    g = out["per_game"]
    # kepuasan ditarik ke prior: tidak lagi 1.0 / 0.0 mentah
    assert g["kuis_kilat"]["kepuasan_mentah"] == 1.0 and g["kuis_kilat"]["kepuasan"] < 1.0
    assert g["tabu_kilat"]["kepuasan_mentah"] == 0.0 and g["tabu_kilat"]["kepuasan"] > 0.0
    assert out["spearman_model_vs_kepuasan"] == 1.0  # urutan model sejalan dengan pengguna


def test_ranker_pakai_model_feedback_hasil_retrain(tmp_path):
    import json
    import shutil

    from models import common
    from models.ranker import LibraryRanker

    for f in (common.LIBRARY_SCORES, common.MODEL_REPORT):
        shutil.copy(f, tmp_path / f.name)
    ranker = LibraryRanker(artifacts_dir=tmp_path)
    before = {it["game_id"]: it["base_score"] for it in ranker.rank()}
    model = {"status": "aktif", "prior": 0.5, "per_game": {
        "tabu_kilat": {"n": 40, "kepuasan": 1.0, "bobot": 0.1333, "judul": "Tabu Kilat"}}}
    (tmp_path / common.FEEDBACK_MODEL.name).write_text(json.dumps(model), encoding="utf-8")
    ranker = LibraryRanker(artifacts_dir=tmp_path)  # tanpa feedback live: pakai hasil retrain
    after = {it["game_id"]: it["base_score"] for it in ranker.rank()}
    assert after["tabu_kilat"] > before["tabu_kilat"]
    assert after["undercover"] == before["undercover"]


def test_train_membaca_feedback_csv(tmp_path):
    import pandas as pd
    from models import train

    p = tmp_path / "feedback.csv"
    pd.DataFrame(_fb_rows("kuis_kilat", 12, 4, 4, 1)).to_csv(p, index=False)
    scores = pd.DataFrame({"game_id": ["kuis_kilat", "undercover"], "base_score": [0.6, 0.4]})
    out = train.train_feedback(scores, path=p)
    assert out["status"] == "aktif" and out["per_game"]["kuis_kilat"]["n"] == 12
