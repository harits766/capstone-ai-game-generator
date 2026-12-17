"""Halaman peserta: tampilan HP untuk ikut main."""
from __future__ import annotations

import streamlit as st

from core import config
from core.contracts import ValidationError
from engine.room import Phase
from engine.store import PlayerView, RoomStore, RoomView
from ui import components as C
from ui import state


def _find(view: RoomView, pid: str) -> PlayerView | None:
    for p in view.players:
        if p.id == pid:
            return p
    return None


def _join_form(store: RoomStore, code: str) -> None:
    st.markdown("### Masuk sebagai peserta")
    name = st.text_input("Nama kamu", key=f"name-{code}",
                         max_chars=config.MAX_NAME_LENGTH, placeholder="Mis. Ana")
    if st.button("Masuk room", key=f"join-{code}", type="primary", width="stretch"):
        try:
            _, pid = store.join(code, name)
        except ValidationError as exc:
            st.error(str(exc))
        else:
            st.session_state[f"pid-{code}"] = pid
            state.set_param("pid", pid)
            st.rerun()


def _my_card(me: PlayerView) -> None:
    st.markdown(f"**{me.name}** · {me.score} poin" + (f" · {me.team_name}" if me.team_name else ""))


def _body(store: RoomStore, code: str, pid: str | None) -> None:
    try:
        view = store.view(code)
    except ValidationError as exc:
        st.error(str(exc))
        return

    if not pid:
        _join_form(store, code)
        return
    me = _find(view, pid)
    if me is None:
        st.error("Sesi peserta tidak ditemukan di room ini. Masuk ulang dengan nama baru.")
        st.session_state.pop(f"pid-{code}", None)
        state.set_param("pid", None)
        if st.button("Masuk ulang", key=f"rejoin-{code}"):
            st.rerun()
        return

    C.phase_bar(view)
    C.timer(view)
    st.divider()
    _my_card(me)
    st.divider()

    if view.phase == Phase.LOBBY:
        st.info("Menunggu host memulai game.")
        C.player_roster(view.players)
    elif view.phase == Phase.BRIEF:
        st.markdown("### Aturan main")
        for rule in view.rules:
            st.markdown(f"- {rule}")
        st.caption(f"{view.total_rounds} ronde · {view.seconds_per_round} detik per ronde")
    elif view.phase == Phase.QUESTION:
        _secret_note(view, pid)
        C.question_block(view, show_answer=False)
        st.caption("Jawaban dibuka sebentar lagi...")
    elif view.phase == Phase.ANSWER:
        _answer(store, code, view, me, pid)
    elif view.phase == Phase.REVEAL:
        C.question_block(view, show_answer=True)
        result = view.last_result
        if result is not None:
            delta = result.deltas.get(pid, 0)
            st.success(f"+{delta} poin ronde ini") if delta else st.warning("0 poin ronde ini")
            if not me.alive:
                st.error("Kamu gugur di ronde ini.")
            if result.saboteur_id and result.saboteur_id == pid:
                st.info("Kamu penyusup ronde ini.")
    elif view.phase == Phase.SCORE:
        C.scoreboard(view.players[:3], title="Puncak sementara", show_team=view.mechanic == "kubu")
        st.caption(f"Ronde {view.round_no}/{view.total_rounds} selesai · "
                   f"{len(view.players)} peserta")
    elif view.phase == Phase.FINAL:
        rank = next((i for i, p in enumerate(view.players, start=1) if p.id == pid), 0)
        st.markdown(f"## 🏁 Selesai · peringkat {rank}")
        st.markdown(f"### {me.score} poin")
        C.scoreboard(view.players[:5], title="Pemain teratas")
    if not me.alive and view.phase not in (Phase.REVEAL, Phase.SCORE, Phase.FINAL):
        st.warning("Kamu sudah gugur. Tetap nonton sampai selesai.")


def _secret_note(view: RoomView, pid: str) -> None:
    """Info rahasia peran ronde ini (pemandu / kata Undercover). Hanya di HP pemiliknya."""
    note = view.notes.get(pid)
    if note:
        st.warning(note)


def _answer(store: RoomStore, code: str, view: RoomView, me: PlayerView, pid: str) -> None:
    q = view.question
    if q is None:
        return
    _secret_note(view, pid)
    if pid in view.spectators and view.saboteur_id != pid:
        st.caption("Kamu tidak menjawab ronde ini. Bantu kubumu secara lisan sampai timer habis.")
        st.caption(f"{view.answered_count}/{view.alive_count - len(view.spectators)} "
                   "peserta sudah menjawab")
        return
    if view.saboteur_id == pid:
        st.warning(f"🕵️ Kamu penyusup ronde ini. Jawaban benar: **{q.answer}**. "
                   "Jangan tekan apa pun, cukup menyesatkan peserta lain secara lisan.")
        C.question_block(view, show_answer=True)
        st.caption("Penyusup tidak mengirim jawaban. Poin didapat bila mayoritas peserta lain salah.")
        return
    if me.answered:
        st.success("Jawaban terkirim. Tunggu peserta lain atau timer habis.")
        C.question_block(view, show_answer=False)
        return
    st.markdown("### Pilih jawabanmu")
    for i, option in enumerate(q.options):
        if st.button(f"{chr(65 + i)}. {option}", key=f"ans-{code}-{view.round_no}-{i}",
                     width="stretch"):
            try:
                store.submit(code, pid, i)
            except ValidationError as exc:
                st.warning(str(exc))
            st.rerun()
    st.caption(f"{view.answered_count}/{view.alive_count} peserta sudah menjawab")


def render(store: RoomStore, code: str, pid: str | None) -> None:
    st.markdown(f"### 📱 Room `{code}`")

    @st.fragment(run_every=config.POLL_SECONDS)
    def live() -> None:
        # Fragment rerun tidak menjalankan main(), jadi tick harus di sini juga.
        store.tick_all()
        current = st.session_state.get(f"pid-{code}") or pid
        _body(store, code, current)

    live()
    if st.button("Keluar", key=f"leave-player-{code}"):
        state.clear_room_params()
        st.session_state.pop(f"pid-{code}", None)
        st.rerun()


