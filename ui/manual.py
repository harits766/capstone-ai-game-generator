"""Halaman Buat Manual: buka room dengan mekanik engine dan soal tulisan host.

Halaman ini sengaja tidak bergantung pada bagian GenAI/ML. Yang dipakai hanya
milik App Developer: mekanik engine, batas sistem, room store, QR, dan timer.
Soal otomatis dari dokumen baru muncul kalau adapter GenAI sudah tersambung.
"""
from __future__ import annotations

import streamlit as st

from core import config
from core.adapters import load_document
from core.contracts import Question, ValidationError
from core.pending import PartUnavailable
from engine import catalog as engine_catalog
from engine import game_content
from engine import library as game_library
from ui import components as C
from ui import specs, state

_MANUAL = "Tulis sendiri"
_DOCUMENT = "Soal otomatis dari dokumen"
_PLACEHOLDER = (
    "Ibu kota Jawa Barat? | Bandung | Bogor | Cirebon | Bekasi | 1\n"
    "Pancasila punya berapa sila? | 4 | 5 | 6 | 7 | 2\n"
    "Bank sampah desa dibuka setiap hari? | Senin | Sabtu | Minggu | Jumat | 2"
)


def _questions_from_document(services, rounds: int) -> list[Question]:
    """Jalur dokumen. Butuh parser dan chain soal dari bagian GenAI."""
    for name, what in (("reader", "Parser dokumen"), ("questions", "Chain pembuat soal")):
        part = services.missing_part(name)
        if part is not None:
            C.missing_part_card(part, what=what)
            return []

    uploaded = st.file_uploader("Dokumen materi (PDF/DOCX/TXT, maks 5 MB)", key="manual-doc",
                               type=["pdf", "docx", "txt", "md"])
    if uploaded is not None:
        try:
            result = load_document(services.reader, uploaded.getvalue(), uploaded.name)
        except ValidationError as exc:
            st.error(str(exc))
        except PartUnavailable as exc:
            C.missing_part_card(exc.missing, what="Parser dokumen")
            return []
        except Exception:
            st.error("Dokumen tidak bisa dibaca oleh parser yang tersambung. Coba file lain.")
        else:
            st.session_state["manual-doc-text"] = result.text
            if result.truncated:
                st.warning("Dokumen dipotong ke 20.000 karakter sesuai batas sistem.")
    text = st.session_state.get("manual-doc-text", "")
    if not text:
        st.info("Unggah dokumen materi dulu.")
        return []
    st.caption(f"Materi aktif: {len(text)} karakter")
    try:
        return services.questions.generate(text, rounds)
    except PartUnavailable as exc:
        C.missing_part_card(exc.missing, what="Chain pembuat soal")
        return []
    except Exception:
        st.error("Chain pembuat soal gagal menghasilkan soal. Pakai 'Tulis sendiri' dulu.")
        return []


def _preview(questions: list[Question]) -> None:
    if not questions:
        return
    with st.expander(f"Lihat {len(questions)} soal yang akan dipakai"):
        for i, q in enumerate(questions, start=1):
            st.markdown(f"**{i}. {q.prompt}**")
            for j, option in enumerate(q.options):
                mark = "✅" if j == q.answer_index else "•"
                st.markdown(f"  {mark} {option}")
            if q.source:
                st.caption(f"Sumber: {q.source[:160]}")


def _pick_game(services):
    games = state.playable_games()
    catalog, missing_catalog = state.catalog_games()
    if missing_catalog is not None:
        C.missing_part_note(missing_catalog)
        st.caption(
            "Sementara ini pilihan di bawah adalah mekanik engine yang sudah jalan, "
            "bukan katalog resmi dan bukan hasil ranking."
        )
    def label(i: int) -> str:
        card = games[i]
        icon = C.MECHANIC_ICON.get(card.mechanic, "🎲")
        suffix = (" · belum dikonfirmasi PM"
                  if card.mechanic in config.ASSUMED_MECHANICS else "")
        return f"{icon} {card.title} · {card.mechanic}{suffix}"

    index = st.selectbox(
        "Game / mekanik", options=list(range(len(games))), key="manual-game",
        format_func=label,
    )
    return games[index]


def _pick_library() -> game_library.LibraryGame | None:
    """Pilih dari 5 game library (data_engineering/catalog/games_catalog.json).

    Mengembalikan game yang dipilih, atau None bila host memakai mekanik engine.
    Pilihan game mengisi timer dan kapasitas pemain dengan default katalog.
    """
    library = game_library.load_library()
    if not library:
        st.caption("Katalog library (data_engineering/catalog/games_catalog.json) belum ada di repo ini. "
                   "Merge origin/main dulu.")
        return None
    with st.expander(f"Katalog library ({len(library)} game)"):
        for g in library:
            status = "siap dimainkan" if g.playable else "mekanik engine belum dibuat"
            if g.uses_content_bank:
                status += ", ada bank konten bawaan"
            st.markdown(
                f"**{g.name}** ({status}) · {g.players_min}-{g.players_max} pemain · "
                f"±{g.duration_min} menit\n\n{g.description}"
            )
    options: list[game_library.LibraryGame | None] = [None, *library]

    def label(g: game_library.LibraryGame | None) -> str:
        if g is None:
            return "Mekanik engine (tanpa game library)"
        return g.name + ("" if g.playable else " · belum bisa dimainkan")

    choice = st.selectbox("Game library", options, key="manual-library", format_func=label)
    if choice is None:
        return None
    if st.session_state.get("manual-library-last") != choice.game_id:
        st.session_state["manual-library-last"] = choice.game_id
        st.session_state["manual-seconds"] = choice.default_seconds
        st.session_state["manual-players"] = choice.max_players_capped
    timers = ", ".join(f"{k.replace('_', ' ')} {v} dtk" for k, v in choice.default_timers_s.items())
    st.caption(
        f"{choice.players_min}-{choice.players_max} pemain di katalog (sistem membatasi maks "
        f"{config.MAX_PLAYERS}) · ±{choice.duration_min} menit · timer bawaan: {timers}"
    )
    with st.expander("Cara main"):
        for step in choice.how_to_play:
            st.markdown(f"- {step}")
    if not choice.playable:
        st.warning(
            f"{choice.name} belum punya mekanik di engine. "
            "Sementara pakai mekanik engine di bawah."
        )
        return None
    return choice


_BANK_HELP = {
    "tabu": "Opsi = kata rahasia + pengecoh, nomor = kata rahasia, #kata terlarang.",
    "frekuensi": "Pertanyaan pendapat; tidak ada jawaban benar (nomor bebas, isi 1).",
    "undercover": "Opsi = kata warga + kata penyusup + pengecoh, nomor = kata PENYUSUP, #kata WARGA.",
    "gelombang": "Soal = spektrum, opsi = posisi berurutan kiri ke kanan, nomor = target, #contoh petunjuk.",
}


def _content_bank_button(library_game, rounds: int) -> None:
    """Game library selain Kuis Kilat main dengan kata/pertanyaan khusus dari bank konten."""
    if library_game is None or not library_game.uses_content_bank:
        return
    st.caption(f"Format {library_game.name}: {_BANK_HELP.get(library_game.mechanic, '')}")
    if not game_content.available(library_game.game_id):
        return
    if st.button(f"Isi dari bank konten {library_game.name} ({rounds} ronde acak)",
                 key="manual-fill-bank"):
        picked = game_content.sample(library_game.game_id, rounds)
        st.session_state["manual-questions-text"] = game_content.to_manual_text(picked)


def render(services) -> None:
    st.title("🛠️ Buat Manual")
    st.caption("Buka room tanpa menunggu bagian AI: mekanik engine + soal tulisan host.")

    library_game = _pick_library()
    game = library_game.to_card() if library_game is not None else _pick_game(services)
    st.caption(game.description)
    if game.mechanic in config.ASSUMED_MECHANICS:
        st.warning(
            f"Mekanik `{game.mechanic}` adalah usulan App Developer, belum dikonfirmasi PM. "
            "Project Plan hanya menamai kuis, survival, dan kubu."
        )
    with st.expander("Aturan main mekanik ini"):
        for rule in game.rules:
            st.markdown(f"- {rule}")

    needed = engine_catalog.min_players(game.mechanic)
    if needed > config.MIN_PLAYERS:
        st.info(f"Mekanik ini butuh minimal {needed} peserta saat game dimulai.")

    title = st.text_input("Nama sesi (opsional)", key="manual-title", max_chars=60,
                          placeholder=game.title)
    rounds = st.slider("Jumlah ronde", config.MIN_ROUNDS, config.MAX_ROUNDS, 3, key="manual-rounds")
    seconds = st.slider("Detik per ronde", config.MIN_SECONDS_PER_ROUND,
                        config.MAX_SECONDS_PER_ROUND, 20, key="manual-seconds")
    max_players = st.slider("Maks peserta", config.MIN_PLAYERS, config.MAX_PLAYERS,
                            config.MAX_PLAYERS, key="manual-players")
    estimate = config.estimate_session_seconds(rounds, seconds)
    st.caption(f"Perkiraan durasi sesi: {estimate // 60} menit {estimate % 60} detik "
               f"(batas {config.MAX_SESSION_SECONDS // 60} menit)")

    doc_ready = services.has("reader") and services.has("questions")
    options = [_MANUAL, _DOCUMENT]
    source = st.radio("Sumber soal", options, key="manual-source", horizontal=True,
                      index=0)
    if not doc_ready and source == _MANUAL:
        st.caption("Soal otomatis dari dokumen belum tersedia; lihat statusnya di pilihan kedua.")

    questions: list[Question] = []
    if source == _DOCUMENT:
        questions = _questions_from_document(services, rounds)
    else:
        _content_bank_button(library_game, rounds)
        if st.button("Isi soal contoh (DUMMY, hanya untuk uji alur)", key="manual-fill-sample"):
            st.session_state["manual-questions-text"] = specs.sample_questions_text()
        raw = st.text_area(
            "Satu soal per baris: Soal? | opsi 1 | opsi 2 | opsi 3 | opsi 4 | nomor jawaban "
            "| #info rahasia (opsional)",
            key="manual-questions-text", height=180, placeholder=_PLACEHOLDER,
        )
        questions, errors = specs.parse_manual_questions(raw)
        for err in errors:
            st.error(err)
        if not raw.strip():
            st.caption(
                f"Tulis minimal {config.MIN_ROUNDS} soal. Jawaban ditandai dengan nomor "
                "pilihan di kolom terakhir."
            )

    _preview(questions)

    problems = []
    if len(questions) < config.MIN_ROUNDS:
        problems.append(
            f"Butuh minimal {config.MIN_ROUNDS} soal untuk membuka room (sekarang {len(questions)})."
        )
    if estimate > config.MAX_SESSION_SECONDS:
        problems.append("Perkiraan durasi melebihi batas 60 menit. Kurangi ronde atau detik.")
    # Halaman yang baru dibuka belum perlu diperingati; cukup saat host sudah mengisi.
    started = bool(questions) or bool(st.session_state.get("manual-questions-text", "").strip())
    for problem in problems:
        st.warning(problem) if started else st.caption(problem)

    if st.button("Buka room", key="manual-create", type="primary", width="stretch",
                 disabled=bool(problems)):
        try:
            spec = specs.build_spec(game, questions, seconds, max_players,
                                    title=title.strip() or game.title)
            room = state.get_store().create_room(spec)
        except ValidationError as exc:
            st.error(str(exc))
        else:
            st.session_state[f"host-token-{room.code}"] = room.host_token
            state.set_param("room", room.code)
            state.set_param("host", room.host_token)
            st.rerun()
