"""Test bagian GenAI tanpa memanggil API: router palsu, validasi ground truth, cadangan tanpa LLM."""
from __future__ import annotations

import io
import json

import pytest

from core import config
from core.contracts import EventProfile, validate_custom_game
from core.llm.client import LLMRouter, LLMUnavailable, ModelSpec, is_rate_limit
from core.llm.document import DocumentParser
from engine.store import RoomStore
from generator import offline
from generator.custom_game import CustomGameChain, DesainGame
from generator.game_content import GameContentChain, ItemBatch, ItemLLM
from generator.questions import QuestionChain, SoalBatch, SoalLLM
from generator.retrieval import quote_in_document, split_chunks, top_chunks

DOC = """Bank sampah desa dibuka setiap hari Sabtu pukul delapan pagi di balai warga.
Sampah organik seperti sisa sayur dan daun kering diolah menjadi kompos dalam waktu enam minggu.
Sampah anorganik seperti botol plastik dan kardus dipilah lalu ditimbang oleh petugas bank sampah.
Setiap kilogram botol plastik dihargai tiga ribu rupiah dan dicatat di buku tabungan warga.
Baterai bekas termasuk sampah berbahaya sehingga harus dikumpulkan di kotak merah khusus.
Warga yang rajin menabung sampah selama tiga bulan mendapat hadiah pupuk kompos gratis.
Minyak jelantah tidak boleh dibuang ke selokan karena menyumbat saluran air warga.
"""


class FakeRouter(LLMRouter):
    """Router palsu: mengembalikan objek antrean tanpa memanggil API."""

    def __init__(self, outputs):
        super().__init__({"GEMINI_API_KEY": "palsu"})
        self.outputs = list(outputs)
        self.prompts: list[str] = []

    def structured(self, schema, system, prompt, temperature=0.5):
        self.prompts.append(prompt)
        if not self.outputs:
            raise LLMUnavailable("habis")
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        self.last_model = "palsu"
        return out


# ------------------------------------------------------------------ router
def test_router_tanpa_key_tidak_punya_model():
    r = LLMRouter({})
    assert r.specs() == [] and not r.has_any
    with pytest.raises(LLMUnavailable):
        r.structured(SoalBatch, "s", "p")


def test_router_urutan_gemini_lalu_openai_dan_cooldown():
    clock = [1000.0]
    r = LLMRouter({"GEMINI_API_KEY": "a", "OPENAI_API_KEY": "b"}, clock=lambda: clock[0])
    names = [s.name for s in r.specs()]
    assert names[0].startswith("gemini") and names[-1].startswith("gpt")
    r.after_error(ModelSpec("gemini", names[0]), RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert names[0] not in [s.name for s in r.specs()]
    clock[0] += 61
    assert names[0] in [s.name for s in r.specs()]


def test_router_batas_harian_openai():
    r = LLMRouter({"OPENAI_API_KEY": "b", "OPENAI_DAILY_CALLS": "2"})
    spec = r.specs()[0]
    r.before_call(spec)
    r.before_call(spec)
    with pytest.raises(LLMUnavailable):
        r.before_call(spec)
    assert r.specs() == []


def test_is_rate_limit():
    assert is_rate_limit(RuntimeError("429 Too Many Requests"))
    assert not is_rate_limit(ValueError("schema"))


# ------------------------------------------------------------------ dokumen
def test_parser_txt_dan_docx():
    p = DocumentParser()
    assert "Bank sampah" in p.read(DOC.encode("utf-8"), "materi.txt")
    from docx import Document

    d = Document()
    d.add_paragraph("Paragraf satu tentang kompos.")
    buf = io.BytesIO()
    d.save(buf)
    assert "kompos" in p.read(buf.getvalue(), "materi.docx")


def test_retrieval_dan_cek_kutipan():
    assert split_chunks(DOC)
    assert "Baterai" in "\n".join(top_chunks(DOC * 5, "baterai berbahaya", k=2))
    assert quote_in_document("Baterai bekas termasuk sampah berbahaya", DOC)
    assert quote_in_document("baterai bekas termasuk  sampah berbahaya,", DOC)
    assert not quote_in_document("Bank sampah buka setiap hari Senin malam di masjid", DOC)


# ------------------------------------------------------------------ soal
def _soal(prompt, quote, answer=0):
    return SoalLLM(prompt=prompt, options=["A1", "B1", "C1", "D1"], answer_index=answer,
                   explanation="x", source_quote=quote)


def test_soal_karangan_ditolak_dan_kekurangan_diisi_cadangan():
    batch = SoalBatch(questions=[
        _soal("Kapan bank sampah buka?", "Bank sampah desa dibuka setiap hari Sabtu pukul delapan pagi"),
        _soal("Soal karangan?", "Bank sampah dibuka setiap Senin malam di masjid raya kota"),
        _soal("Opsi tidak valid?", "Baterai bekas termasuk sampah berbahaya", answer=9),
    ])
    chain = QuestionChain(FakeRouter([batch]))
    qs = chain.generate(DOC, 3, "sampah")
    assert len(qs) == 3
    assert qs[0].prompt == "Kapan bank sampah buka?"
    assert chain.last_report["lolos_llm"] == 1 and chain.last_report["ditolak"] == 2
    assert all(quote_in_document(q.source, DOC) for q in qs)


def test_soal_tanpa_llm_pakai_isian_dari_materi():
    chain = QuestionChain(LLMRouter({}))
    qs = chain.generate(DOC, 5)
    assert len(qs) >= config.MIN_ROUNDS
    for q in qs:
        assert q.prompt.startswith("Lengkapi:") and q.source in DOC
        assert q.answer not in q.prompt


# ------------------------------------------------------------------ konten game
def test_konten_undercover_divalidasi_dan_cadangan_bank():
    batch = ItemBatch(items=[
        ItemLLM(prompt="Undercover", options=["Teh", "Kopi"], answer_index=1),
        ItemLLM(prompt="Undercover", options=["A", "B", "C", "D"], answer_index=1),  # bukan 2 kata
    ])
    chain = GameContentChain(FakeRouter([batch]))
    qs = chain.generate("undercover", 4, "kantin")
    assert len(qs) == 4
    assert qs[0].options == ("Teh", "Kopi") and chain.last_report["llm"] == 1 and chain.last_report["bank"] == 3
    assert all(len(q.options) == 2 for q in qs)


def test_konten_gelombang_dan_frekuensi_dinormalisasi():
    batch = ItemBatch(items=[ItemLLM(prompt="x", options=["Dingin", "Panas"], answer_index=0)])
    q = GameContentChain(FakeRouter([batch])).generate("gelombang_pikiran", 3)[0]
    assert q.prompt == "Dingin ↔ Panas"
    batch = ItemBatch(items=[ItemLLM(prompt="Sebut 1 jajanan pasar", options=["Klepon", "Onde"], answer_index=0)])
    q = GameContentChain(FakeRouter([batch])).generate("satu_frekuensi", 3)[0]
    assert q.prompt == "Sebut 1 jajanan pasar" and q.options == ("jawaban bebas", "diketik di HP")


def test_konten_tanpa_llm_dari_bank():
    for gid in ("tabu_kilat", "satu_frekuensi", "gelombang_pikiran"):
        assert len(GameContentChain(LLMRouter({})).generate(gid, 5)) == 5


# ------------------------------------------------------------------ desainer
def test_desainer_memperbaiki_sekali_sampai_lolos_aturan_kunci():
    bad = DesainGame(title="Rebutan", mechanic="kuis", description="d", rules=["a", "b"])
    good = DesainGame(title="Rebutan Sirah", mechanic="kuis", description="d",
                      rules=["Host membacakan tema.", "Peserta menjawab di HP.", "Cepat dapat bonus.",
                             "Skor diumumkan host."])
    router = FakeRouter([bad, good])
    card = CustomGameChain(router).design("rebutan jawab sirah nabi")
    assert card.is_custom and validate_custom_game(card) == []
    assert "melanggar" in router.prompts[1]


def test_desainer_tanpa_llm_template_lolos_aturan_kunci():
    for idea in ("game tim lawan tim", "ada penyusup rahasia", "siapa salah gugur", "kuis biasa"):
        card = CustomGameChain(LLMRouter({})).design(idea)
        assert validate_custom_game(card) == [], idea
    assert offline.template_custom_game("ada penyusup").mechanic == "undercover"
    assert offline.template_custom_game("rebutan cepat").mechanic == "kuis"


# ------------------------------------------------------------------ agent
@pytest.fixture
def services():
    from core.adapters import build_services
    return build_services({})


def test_planner_cadangan_menyiapkan_room_yang_bisa_dibuka(services):
    reply = services.agent.reply("kajian 12 orang 20 menit tentang sampah", [], DOC, None)
    assert reply.offline and reply.room_spec is not None
    assert reply.room_spec.game.game_id == "kuis_kilat"
    assert "rekomendasi_game" in reply.tool_calls and "siapkan_room" in reply.tool_calls
    room = RoomStore().create_room(reply.room_spec)
    assert room.code


def test_planner_tanpa_materi_pilih_game_bank_konten(services):
    reply = services.agent.reply("arisan keluarga 8 orang 15 menit", [], "", None)
    assert reply.room_spec is not None
    assert reply.room_spec.game.game_id != "kuis_kilat"
    assert reply.room_spec.max_players == 8
    assert config.estimate_session_seconds(reply.room_spec.rounds,
                                           reply.room_spec.seconds_per_round) <= 15 * 60 + 60


def test_planner_game_custom(services):
    reply = services.agent.reply("tolong bikin game baru: tim lawan tim tebak ayat", [], DOC, None)
    assert reply.room_spec is not None and reply.room_spec.game.is_custom


def test_agent_llm_gagal_pindah_ke_planner(services, monkeypatch):
    from agent.game_master import GameMaster

    agent = services.agent
    agent.router.keys["GEMINI_API_KEY"] = "palsu"
    try:
        monkeypatch.setattr(GameMaster, "_run_agent", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("429")))
        reply = agent.reply("kelas 10 orang 15 menit", [], DOC, EventProfile())
        assert reply.offline and "cadangan" in reply.text
    finally:
        agent.router.keys.pop("GEMINI_API_KEY", None)


def test_tool_langchain_membungkus_7_tool(services):
    from agent.game_master import TOOL_SPECS, build_tools

    session = services.agent.new_session(DOC, EventProfile(players=10, duration_minutes=15))
    tools = build_tools(session)
    assert [t.name for t in tools] == list(TOOL_SPECS) and len(tools) == 7
    by = {t.name: t for t in tools}
    out = json.loads(by["rekomendasi_game"].invoke({"n": 2}))
    assert len(out["ranking"]) == 2
    out = json.loads(by["siapkan_room"].invoke({"game_id": "tabu_kilat", "rounds": 4}))
    assert out["siap"] and session.room_spec.rounds == 4
    out = json.loads(by["cek_tren"].invoke({"game_id": "undercover"}))
    assert "skor_ml" in out
    out = json.loads(by["siapkan_room"].invoke({"game_id": "tidak_ada"}))
    assert "error" in out


def test_agent_langchain_menjalankan_tool_sampai_room_siap(services, monkeypatch):
    """Jalur agent LLM asli (create_agent + middleware) dengan chat model palsu yang memanggil tool."""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    class ToolFake(GenericFakeChatModel):
        def bind_tools(self, tools, **kw):
            return self

    msgs = iter([
        AIMessage(content="", tool_calls=[{"name": "atur_profil_acara", "id": "1",
                                           "args": {"players": 10, "duration_minutes": 15}}]),
        AIMessage(content="", tool_calls=[{"name": "rekomendasi_game", "args": {"n": 3}, "id": "2"}]),
        AIMessage(content="", tool_calls=[{"name": "siapkan_room", "id": "3",
                                           "args": {"game_id": "undercover", "rounds": 5}}]),
        AIMessage(content="Undercover siap, tekan Buka room."),
    ])
    agent = services.agent
    monkeypatch.setattr(agent.router, "chat_models",
                        lambda temperature=0.3: [(ModelSpec("gemini", "palsu"), ToolFake(messages=msgs))])
    steps: list[str] = []
    reply = agent.reply("kelas 10 orang", [{"role": "user", "content": "kelas 10 orang"}], "", None,
                        on_step=steps.append)
    # Langkah proses dilaporkan ke UI chat satu per satu, termasuk dari thread tool LangChain.
    assert steps[:4] == ["guardrail", "llm", "atur_profil_acara", "rekomendasi_game"]
    assert "siapkan_room" in steps
    assert not reply.offline
    assert reply.text.startswith("Undercover siap")
    assert reply.room_spec.game.game_id == "undercover" and reply.room_spec.rounds == 5
    assert reply.room_spec.max_players == 10


# ------------------------------------------------------------------ guardrail (sama dengan solo)
def test_guardrail_topik_di_luar_game_tidak_membuat_room(services):
    reply = services.agent.reply("buatin kode python buat scraping dong", [], "", None)
    assert reply.room_spec is None and "cuma bisa bantu urusan game" in reply.text
    reply = services.agent.reply("halo", [], "", None)
    assert reply.room_spec is None and reply.tool_calls == ["guardrail"]


def test_guardrail_kuota_pesan_ai_per_jam():
    from agent import guardrails
    log: list[float] = []
    for i in range(guardrails.AI_MSGS_PER_HOUR):
        assert guardrails.session_limited(log, now=1000.0 + i) == ""
    assert "per jam" in guardrails.session_limited(log, now=1100.0)
    assert guardrails.session_limited(log, now=1000.0 + 3700) == ""  # jendela 1 jam bergeser


def test_guardrail_kuota_habis_pakai_planner_cadangan():
    from agent.game_master import GameMaster
    from agent import guardrails

    class _Router(FakeRouter):
        def chat_models(self, temperature=0.3):
            return [("x", object())]

    gm = GameMaster(_Router([]))
    log = [0.0] * guardrails.AI_MSGS_PER_HOUR
    import time as _t
    log[:] = [_t.time()] * guardrails.AI_MSGS_PER_HOUR
    reply = gm.reply("kajian 12 orang 20 menit", [], "", None, ai_log=log)
    assert reply.offline and "Mode hemat" in reply.text


def test_guardrail_pesan_dipotong():
    from agent import guardrails
    assert len(guardrails.clip("a" * 5000)) == guardrails.MAX_CHAT_CHARS
