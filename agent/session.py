"""7 tool Game Master sebagai fungsi Python biasa, berbagi state satu balasan.

Tool:
1. atur_profil_acara   : simpan jumlah peserta, durasi, jenis acara, mode, topik
2. rekomendasi_game    : ranking library 5 game dari model ML (LibraryRanker)
3. cek_tren            : data tren mingguan asli (Data Engineer) + skor ML satu game
4. baca_dokumen        : potongan materi yang relevan dengan pertanyaan
5. buat_soal           : soal kuis dari materi (Kuis Kilat) / konten khusus 4 game lain
6. rancang_game_custom : ide bebas -> game custom yang lolos aturan kunci
7. siapkan_room        : rakit RoomSpec (app yang membuka room + validasi batas sistem)

Fungsi mengembalikan dict ringkas (masuk ke konteks LLM). Tidak boleh import streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from core import config
from core.contracts import AgentReply, EventProfile, GameCard, Question, RoomSpec, ValidationError
from generator.retrieval import top_chunks

EVENT_TYPES = ("kajian", "kelas", "sosialisasi", "arisan")


@dataclass
class GameMasterSession:
    ranker: Any = None  # models.ranker.LibraryRanker (boleh None)
    questions: Any = None  # generator.questions.QuestionChain
    content: Any = None  # generator.game_content.GameContentChain
    designer: Any = None  # generator.custom_game.CustomGameChain
    document_text: str = ""
    profile: EventProfile = field(default_factory=EventProfile)
    games: list[GameCard] = field(default_factory=list)
    generated: dict[str, list[Question]] = field(default_factory=dict)
    custom: GameCard | None = None
    room_spec: RoomSpec | None = None
    tool_calls: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # Dipanggil tiap tool jalan (nama tool), buat status proses di UI chat.
    listener: Any = None

    def _log(self, name: str) -> None:
        self.tool_calls.append(name)
        if self.listener is not None:
            try:
                self.listener(name)
            except Exception:  # UI rusak jangan bikin agent gagal
                pass

    # ------------------------------------------------------------ tool 1
    def atur_profil_acara(self, players: int | None = None, duration_minutes: int | None = None,
                          event_type: str | None = None, mode: str | None = None,
                          topic: str | None = None) -> dict:
        self._log("atur_profil_acara")
        p = self.profile
        changes: dict[str, Any] = {}
        if players:
            changes["players"] = config.clamp(int(players), config.MIN_PLAYERS, config.MAX_PLAYERS)
        if duration_minutes:
            changes["duration_minutes"] = config.clamp(int(duration_minutes), 5,
                                                       config.MAX_SESSION_SECONDS // 60)
        if event_type:
            et = event_type.strip().lower()
            changes["event_type"] = "kajian" if et == "pengajian" else et
        if mode and mode.lower() in ("online", "offline"):
            changes["mode"] = mode.lower()
        if topic:
            changes["topic"] = topic.strip()[:120]
        self.profile = replace(p, **changes)
        out = self.profile.to_dict()
        if players and int(players) > config.MAX_PLAYERS:
            out["catatan"] = f"Peserta dibatasi maksimal {config.MAX_PLAYERS} per room."
        return out

    # ------------------------------------------------------------ tool 2
    def rekomendasi_game(self, n: int = 3) -> dict:
        self._log("rekomendasi_game")
        if self.ranker is None:
            return {"error": "Ranking ML belum tersambung."}
        ranked = self.ranker.rank(self.profile)
        self.games = [it["card"] for it in ranked]
        rows = []
        for it in ranked[: max(1, int(n))]:
            rows.append({
                "game_id": it["game_id"], "judul": it["title"], "skor": it["score"],
                "skor_tren": round(it["trend_score"], 3), "daya_tarik": round(it["appeal_score"], 3),
                "perkiraan_minat_minggu_depan": f"{it['trend_delta']:+.0%}",
                "cocok_acara": it["fit"], "bisa_dimainkan": it["playable"],
                "konten": "soal dari materi" if it["game_id"] == "kuis_kilat" else "bank kata/pertanyaan + AI",
            })
        return {"profil": self.profile.to_dict(), "ranking": rows,
                "sumber": "model ML (tren Wikipedia+Google Trends ID, daya tarik BGG, kecocokan acara)"}

    # ------------------------------------------------------------ tool 3
    def cek_tren(self, game_id: str) -> dict:
        self._log("cek_tren")
        try:
            from engine import trend_data
            rows = [r for r in trend_data.latest_summary() if r.game_id == game_id]
        except Exception:
            rows = []
        out: dict[str, Any] = {"game_id": game_id}
        if rows:
            r = rows[0]
            out.update(minggu=r.week, wikipedia_views=int(r.wiki_views),
                       perubahan_wiki=None if r.wiki_change_pct is None else f"{r.wiki_change_pct:+.0f}%",
                       google_trends_id=round(r.gtrends, 1))
        if self.ranker is not None:
            for it in self.ranker.rank(self.profile):
                if it["game_id"] == game_id:
                    out.update(skor_ml=it["score"], prediksi_minggu_depan=f"{it['trend_delta']:+.0%}")
        if len(out) == 1:
            out["error"] = "Data tren untuk game ini tidak ditemukan."
        return out

    # ------------------------------------------------------------ tool 4
    def baca_dokumen(self, query: str = "") -> dict:
        self._log("baca_dokumen")
        if not self.document_text:
            return {"ada_dokumen": False, "catatan": "Host belum mengunggah materi."}
        chunks = top_chunks(self.document_text, query or self.profile.topic, k=3)
        return {"ada_dokumen": True, "panjang_karakter": len(self.document_text),
                "potongan": [c[:700] for c in chunks]}

    # ------------------------------------------------------------ tool 5
    def buat_soal(self, game_id: str = "kuis_kilat", rounds: int | None = None,
                  topic: str | None = None) -> dict:
        self._log("buat_soal")
        rounds = config.clamp(int(rounds or self.default_rounds()), config.MIN_ROUNDS, config.MAX_ROUNDS)
        topic = topic or self.profile.topic
        if game_id == "kuis_kilat" or game_id.startswith("custom"):
            if not self.document_text:
                return {"error": "Soal kuis dibuat dari materi, tapi host belum mengunggah dokumen. "
                                 "Minta host unggah materi, atau pilih game dengan bank konten."}
            qs = self.questions.generate(self.document_text, rounds, topic) if self.questions else []
            report = getattr(self.questions, "last_report", {})
        else:
            qs = self.content.generate(game_id, rounds, topic, self.document_text) if self.content else []
            report = getattr(self.content, "last_report", {})
        self.generated[game_id] = list(qs)
        return {"game_id": game_id, "jumlah": len(qs), "laporan": report,
                "contoh": [{"soal": q.prompt, "jawaban": q.answer} for q in qs[:2]]}

    # ------------------------------------------------------------ tool 6
    def rancang_game_custom(self, idea: str) -> dict:
        self._log("rancang_game_custom")
        from core.contracts import validate_custom_game

        if self.designer is None:
            return {"error": "Desainer game custom belum tersambung."}
        card = self.designer.design(idea)
        problems = validate_custom_game(card)
        if not problems:
            self.custom = card
        return {"game_id": card.game_id, "judul": card.title, "mekanik": card.mechanic,
                "aturan": list(card.rules), "lolos_aturan_kunci": not problems, "masalah": problems}

    # ------------------------------------------------------------ tool 7
    def siapkan_room(self, game_id: str, rounds: int | None = None,
                     seconds_per_round: int | None = None, max_players: int | None = None) -> dict:
        self._log("siapkan_room")
        card = self._card(game_id)
        if card is None:
            return {"error": f"Game '{game_id}' tidak dikenal atau belum bisa dimainkan."}
        seconds = config.clamp(int(seconds_per_round or self._default_seconds(game_id)),
                               config.MIN_SECONDS_PER_ROUND, config.MAX_SECONDS_PER_ROUND)
        rounds = config.clamp(int(rounds or self.default_rounds(seconds)), config.MIN_ROUNDS,
                              config.MAX_ROUNDS)
        key = "kuis_kilat" if card.is_custom else game_id
        qs = self.generated.get(game_id) or self.generated.get(key) or []
        if len(qs) < rounds:
            self.buat_soal(key, rounds)
            qs = self.generated.get(key, [])
        if len(qs) < config.MIN_ROUNDS:
            return {"error": f"Soal/konten baru {len(qs)}, butuh minimal {config.MIN_ROUNDS}."}
        rounds = min(rounds, len(qs))
        # durasi total dijaga di bawah 60 menit
        while rounds > config.MIN_ROUNDS and \
                config.estimate_session_seconds(rounds, seconds) > config.MAX_SESSION_SECONDS:
            rounds -= 1
        players = config.clamp(int(max_players or max(self.profile.players, config.MIN_PLAYERS)),
                               config.MIN_PLAYERS, config.MAX_PLAYERS)
        try:
            spec = RoomSpec(game=card, questions=tuple(qs[:rounds]), seconds_per_round=seconds,
                            max_players=players, title=card.title,
                            event_profile=self.profile.to_dict())
            spec.validate()
        except ValidationError as exc:
            return {"error": str(exc)}
        self.room_spec = spec
        est = config.estimate_session_seconds(rounds, seconds)
        return {"siap": True, "game": card.title, "ronde": rounds, "detik_per_ronde": seconds,
                "maks_peserta": players, "perkiraan_menit": round(est / 60, 1)}

    # ------------------------------------------------------------ helper
    def default_rounds(self, seconds: int | None = None) -> int:
        return config.rounds_for_duration(self.profile.duration_minutes,
                                          seconds or config.MIN_SECONDS_PER_ROUND * 2)

    def _default_seconds(self, game_id: str) -> int:
        from engine import library

        for g in library.load_library():
            if g.game_id == game_id:
                return g.default_seconds
        return 20

    def _card(self, game_id: str) -> GameCard | None:
        if self.custom is not None and game_id in (self.custom.game_id, "custom"):
            return self.custom
        from engine import library

        for g in library.load_library():
            if g.game_id == game_id and g.playable:
                card = g.to_card()
                ranked = {c.game_id: c for c in self.games}
                if game_id in ranked:
                    card = replace(card, score=ranked[game_id].score,
                                   trend_delta=ranked[game_id].trend_delta)
                return card
        return None

    def reply(self, text: str, offline: bool) -> AgentReply:
        return AgentReply(text=text, games=list(self.games[:3]), room_spec=self.room_spec,
                          tool_calls=list(self.tool_calls), offline=offline)
