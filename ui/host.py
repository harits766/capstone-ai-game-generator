"""Halaman host: tampilan HP untuk memandu room."""
from __future__ import annotations

import streamlit as st

from core import config
from core.contracts import ValidationError
from engine.room import Phase
from engine.store import RoomStore, RoomView
from ui import components as C
from ui import state


def _step(store: RoomStore, code: str, token: str, view: RoomView, label: str = "Lanjut") -> None:
    try:
        store.advance(code, token, version=view.version)
    except ValidationError as exc:
        st.warning(str(exc))
    st.rerun()


def _primary_button(label: str, key: str) -> bool:
    return st.button(label, key=key, type="primary", width="stretch")


def _lobby(store: RoomStore, code: str, token: str, view: RoomView) -> None:
    C.share_links(code, token, state)
    st.markdown("#### Peserta yang sudah masuk")
    C.player_roster(view.players)
    n = len(view.players)
    st.caption(f"{n}/{view.max_players} peserta · minimal {config.MIN_PLAYERS} untuk mulai")
    if _primary_button("Mulai game", key=f"start-{code}"):
        try:
            store.start(code, token, version=view.version)
        except ValidationError as exc:
            st.error(str(exc))
        st.rerun()


def _brief(code: str, view: RoomView) -> None:
    st.markdown("### Aturan main")
    for rule in view.rules:
        st.markdown(f"- {rule}")
    st.info(C.role_hint(view.mechanic))
    st.caption(f"{view.total_rounds} ronde · {view.seconds_per_round} detik per ronde · "
               f"{len(view.players)} peserta")


def _answer_stats(view: RoomView) -> None:
    st.metric("Sudah menjawab", f"{view.answered_count}/{view.alive_count}")


def _host_actions(store: RoomStore, code: str, token: str, view: RoomView) -> None:
    """Aksi host khusus game: gabung jawaban Satu Frekuensi, vonis Mr. White."""
    board = view.board
    if board is None or not board.actions:
        return
    for action, label in board.actions:
        payload = None
        if action == "merge":
            labels = dict(board.merge_options)
            payload = st.multiselect("Jawaban yang maksudnya sama", list(labels),
                                     format_func=labels.get, key=f"merge-{code}-{view.round_no}")
            if len(payload) < 2:
                st.caption("Pilih minimal 2 kelompok untuk digabung.")
                continue
        if st.button(label, key=f"hact-{code}-{view.round_no}-{action}", width="stretch"):
            try:
                store.host_act(code, token, action, payload, version=view.version)
            except ValidationError as exc:
                st.warning(str(exc))
            st.rerun()


def _host_body(store: RoomStore, code: str, token: str) -> None:
    try:
        view = store.view(code)
    except ValidationError as exc:
        st.error(str(exc))
        if st.button("Kembali ke beranda", key=f"home-{code}"):
            state.clear_room_params()
            st.rerun()
        return

    C.phase_bar(view)
    C.timer(view)

    if view.phase == Phase.LOBBY:
        _lobby(store, code, token, view)
    elif view.phase == Phase.BRIEF:
        _brief(code, view)
        if _primary_button("Mulai ronde 1", key=f"brief-{code}"):
            _step(store, code, token, view)
    elif view.phase in (Phase.QUESTION, Phase.ANSWER) and not view.uses_choices:
        C.board_block(view)
        _host_actions(store, code, token, view)
        label = ("Mulai sekarang" if view.phase == Phase.QUESTION else "Lanjut langkah berikutnya")
        if _primary_button(label, key=f"next-{code}-{view.step}"):
            _step(store, code, token, view)
    elif view.phase == Phase.QUESTION:
        C.question_block(view)
        if _primary_button("Buka jawaban sekarang", key=f"open-{code}"):
            _step(store, code, token, view)
    elif view.phase == Phase.ANSWER:
        _answer_stats(view)
        C.question_block(view)
        if _primary_button("Tutup jawaban & tampilkan pembahasan", key=f"close-{code}"):
            _step(store, code, token, view)
    elif view.phase == Phase.REVEAL:
        result = view.last_result
        if view.uses_choices:
            C.question_block(view, show_answer=True)
            if result is not None and result.note:
                st.caption(result.note)
        else:
            C.result_block(view)
        if result is not None and result.eliminated:
            st.error("Gugur: " + ", ".join(result.eliminated))
        if _primary_button("Lanjut ke skor", key=f"reveal-{code}"):
            _step(store, code, token, view)
    elif view.phase == Phase.SCORE:
        C.scoreboard(view.players, show_team=view.has_teams)
        C.team_scores(view)
        last = view.round_no >= view.total_rounds
        if _primary_button("Selesai" if last else "Ronde berikutnya", key=f"score-{code}"):
            _step(store, code, token, view)
    elif view.phase == Phase.FINAL:
        _final(view)

    with st.expander("Kontrol host"):
        if view.phase != Phase.FINAL:
            if st.button("Akhiri game sekarang", key=f"end-{code}"):
                try:
                    store.end(code, token, version=view.version)
                except ValidationError as exc:
                    st.warning(str(exc))
                st.rerun()
        st.caption(f"Room `{code}` · versi state {view.version} · "
                   f"mekanik {view.mechanic}")


def _final(view: RoomView) -> None:
    st.markdown("## 🏁 Game selesai")
    top = view.players[:3]
    if top:
        medals = ["🥇", "🥈", "🥉"]
        for i, p in enumerate(top):
            st.markdown(f"### {medals[i]} {p.name} — {p.score} poin")
    if view.has_teams and view.team_totals:
        winner, score = view.team_totals[0]
        st.success(f"Kubu terbaik: {winner} ({score:g})")
    C.scoreboard(view.players, title="Papan skor akhir", show_team=view.has_teams)
    st.caption("Bagikan link room untuk sesi baru, atau kembali ke halaman Buat Manual.")
    from ui import feedback

    feedback.form(view, "host", "host")


def render(store: RoomStore, code: str, token: str) -> None:
    st.markdown(f"### 🎛️ Host · room `{code}`")

    @st.fragment(run_every=config.POLL_SECONDS)
    def live() -> None:
        # Fragment rerun tidak menjalankan main(), jadi tick harus di sini juga.
        store.tick_all()
        _host_body(store, code, token)

    live()
    if st.button("Keluar dari room", key=f"leave-host-{code}"):
        state.clear_room_params()
        st.rerun()


