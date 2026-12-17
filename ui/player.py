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
    if view.paused:
        st.info("⏸ Game lagi dijeda host. Tunggu sebentar ya.")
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
    elif view.phase == Phase.QUESTION and not view.uses_choices:
        _panel(store, code, view, pid)
    elif view.phase == Phase.QUESTION:
        _secret_note(view, pid)
        C.question_block(view, show_answer=False)
        st.caption("Jawaban dibuka sebentar lagi...")
    elif view.phase == Phase.ANSWER and not view.uses_choices:
        _panel(store, code, view, pid)
    elif view.phase == Phase.ANSWER:
        _answer(store, code, view, me, pid)
    elif view.phase == Phase.REVEAL:
        if view.uses_choices:
            C.question_block(view, show_answer=True)
        else:
            C.result_block(view)
        result = view.last_result
        if result is not None:
            delta = result.deltas.get(pid, 0)
            st.success(f"+{delta} poin ronde ini") if delta else st.warning("0 poin ronde ini")
            if not me.alive:
                st.error("Kamu gugur di ronde ini.")
    elif view.phase == Phase.SCORE:
        C.scoreboard(view.players[:3], title="Puncak sementara", show_team=view.has_teams)
        C.team_scores(view)
        st.caption(f"Ronde {view.round_no}/{view.total_rounds} selesai · "
                   f"{len(view.players)} peserta")
    elif view.phase == Phase.FINAL:
        rank = next((i for i, p in enumerate(view.players, start=1) if p.id == pid), 0)
        st.markdown(f"## 🏁 Selesai · peringkat {rank}")
        st.markdown(f"### {me.score} poin")
        C.scoreboard(view.players[:5], title="Pemain teratas")
        from ui import feedback

        feedback.form(view, "peserta", pid)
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
    if pid in view.spectators:
        st.caption("Kamu tidak menjawab ronde ini. Bantu kubumu secara lisan sampai timer habis.")
        st.caption(f"{view.answered_count}/{view.alive_count - len(view.spectators)} "
                   "peserta sudah menjawab")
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


def _send(store: RoomStore, code: str, pid: str, value) -> None:
    try:
        store.send(code, pid, value)
    except ValidationError as exc:
        st.warning(str(exc))
    st.rerun()


def _panel(store: RoomStore, code: str, view: RoomView, pid: str) -> None:
    """Tampilan HP game library versi solo: teks, slider, voting, arah, tombol aksi."""
    panel = view.panels.get(pid)
    if panel is None:
        st.info("Tunggu sebentar...")
        return
    C.panel_block(panel)
    key = f"{code}-{view.round_no}-{view.step}"
    if panel.kind == "wait" or view.phase != Phase.ANSWER:
        return
    if panel.kind == "text":
        if panel.done:
            return
        with st.form(f"text-{key}", clear_on_submit=True, border=False):
            value = st.text_input("Jawaban", key=f"txt-{key}", max_chars=60,
                                  label_visibility="collapsed", placeholder="Ketik di sini...")
            if st.form_submit_button("Kirim", type="primary", width="stretch"):
                _send(store, code, pid, value)
    elif panel.kind == "slider":
        value = st.slider("Posisi", 0, 100, int(panel.value if panel.value is not None else 50),
                          key=f"sl-{key}")
        label = "🔒 Ubah tebakan" if panel.done else "🔒 Kunci tebakan"
        if st.button(label, key=f"slb-{key}", type="primary", width="stretch"):
            _send(store, code, pid, value)
        if panel.done:
            st.caption(f"Tebakan kamu: {panel.value}. Boleh digeser lagi sampai semua kunci.")
    elif panel.kind in ("vote", "direction"):
        if panel.done:
            chosen = dict(panel.options).get(panel.value, panel.value)
            st.success(f"Pilihan kamu: {chosen}. Tunggu yang lain...")
            return
        for value, label in panel.options:
            if st.button(label, key=f"opt-{key}-{value}", width="stretch"):
                _send(store, code, pid, value)
    elif panel.kind == "actions":
        cols = st.columns(len(panel.options))
        for col, (action, label) in zip(cols, panel.options):
            with col:
                if st.button(label, key=f"act-{key}-{panel.arg}-{action}", width="stretch",
                             type="primary" if action in ("ok", "buzz") else "secondary"):
                    try:
                        store.act(code, pid, action, arg=panel.arg)
                    except ValidationError as exc:
                        st.warning(str(exc))
                    st.rerun()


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


