"""Komponen tampilan yang dipakai halaman host dan peserta."""
from __future__ import annotations

import io
from typing import Iterable

import qrcode
import streamlit as st

from core import config
from core.contracts import GameCard
from core.pending import MissingPart
from engine.catalog import mechanic_hint
from engine.store import PlayerView, RoomView

MECHANIC_ICON = {
    "quiz": "🧠", "survival": "💀", "kubu": "⚔️", "kuis": "⚡",
    "tabu": "🤐", "frekuensi": "📻", "undercover": "🎭", "gelombang": "🌊",
}
MECHANIC_NAME = {
    "quiz": "Kuis", "survival": "Survival", "kubu": "Kubu", "kuis": "Kuis Kilat",
    "tabu": "Tabu Kilat", "frekuensi": "Satu Frekuensi", "undercover": "Undercover",
    "gelombang": "Gelombang Pikiran",
}


def fmt_clock(seconds: int) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def qr_image(url: str) -> io.BytesIO:
    qr = qrcode.QRCode(version=None, box_size=6, border=2,
                       error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="#111827", back_color="white").save(buf, format="PNG")
    buf.seek(0)
    return buf


def mechanic_label(mechanic: str) -> str:
    """Ikon + nama mekanik."""
    icon = MECHANIC_ICON.get(mechanic, "🎲")
    return f"{icon} {MECHANIC_NAME.get(mechanic, mechanic)}"


def game_card(card: GameCard, show_rules: bool = False) -> None:
    """Kartu game. Skor dan tren hanya tampil bila ranking ML sudah mengisinya."""
    with st.container(border=True):
        st.markdown(f"### {MECHANIC_ICON.get(card.mechanic, '🎲')} {card.title}")
        bits = [f"Mekanik **{card.mechanic}**"]
        if card.is_custom:
            bits.append("GAME CUSTOM")
        if card.score:
            bits.append(f"skor {card.score:.2f}")
            bits.append(f"tren {'+' if card.trend_delta >= 0 else ''}{card.trend_delta:.2f}")
        else:
            bits.append("belum diberi skor ranking")
        st.caption(" · ".join(bits))
        st.write(card.description)
        if show_rules and card.rules:
            for rule in card.rules:
                st.markdown(f"- {rule}")


def missing_part_card(part: MissingPart, what: str = "") -> None:
    """Kartu status untuk bagian peran lain yang belum ada.

    Menjelaskan apa yang tidak bisa jalan, kenapa, siapa pemiliknya, file apa
    yang harus dibuat, dan langkah berikutnya. Tidak pernah traceback.
    """
    with st.container(border=True):
        st.warning(f"**{what or part.title} belum tersedia.**")
        st.markdown(
            f"- **Menunggu:** {part.paths_text}\n"
            f"- **Penanggung jawab:** {part.owner} ({part.role})\n"
            f"- **Disambungkan di:** `{part.adapter}`"
        )
        if part.blocks:
            st.markdown("- **Yang ikut tertahan:** " + ", ".join(part.blocks))
        if part.next_step:
            st.markdown(f"- **Langkah berikutnya:** {part.next_step}")
        st.caption("Format data yang app harapkan: " + part.expects)
        st.caption("Daftar lengkap ada di MISSING.md.")


def missing_part_note(part: MissingPart) -> None:
    """Versi satu baris, untuk ditempel di bawah widget."""
    st.caption(
        f"⚠️ {part.title} belum tersedia · menunggu {part.paths_text} dari "
        f"{part.owner} ({part.role}). Detail: MISSING.md."
    )


def share_links(code: str, host_token: str | None, from_state) -> None:
    player = from_state.room_url(code)
    with st.container(border=True):
        st.markdown(f'<div class="muted">KODE ROOM</div><div class="code">{code}</div>',
                    unsafe_allow_html=True)
        col_qr, col_links = st.columns([1, 1.3])
        with col_qr:
            st.image(qr_image(player), caption="Peserta scan QR ini", width="stretch")
        with col_links:
            st.write("**Link peserta** (buka di HP):")
            st.code(player, language=None)
            if host_token:
                st.write("**Link host** (jangan dibagikan ke peserta):")
                st.code(from_state.host_url(code, host_token), language=None)


def player_roster(players: Iterable[PlayerView], show_team: bool = False) -> None:
    rows = []
    for i, p in enumerate(players, start=1):
        status = "hidup" if p.alive else "gugur"
        team = f" · {p.team_name}" if show_team and p.team_name else ""
        rows.append(f"| {i} | {p.name}{team} | {p.score} | {status} |")
    if not rows:
        st.info("Belum ada peserta. Bagikan link atau QR di atas.")
        return
    st.markdown("| # | Peserta | Poin | Status |\n|--:|---|--:|---|\n" + "\n".join(rows))


def scoreboard(players: Iterable[PlayerView], title: str = "Papan skor",
               show_team: bool = False) -> None:
    st.markdown(f"#### {title}")
    player_roster(players, show_team=show_team)


def timer(view: RoomView) -> None:
    if view.deadline is None:
        return
    total = (view.step_seconds or view.seconds_per_round) if view.phase.value == "answer" \
        else max(view.seconds_left, 1)
    fraction = min(1.0, max(0.0, view.seconds_left / max(1, total)))
    if view.paused:
        st.progress(fraction, text=f"⏸ Dijeda host · sisa {fmt_clock(view.seconds_left)}")
        return
    st.progress(fraction, text=f"⏱ {fmt_clock(view.seconds_left)}")


def phase_bar(view: RoomView) -> None:
    parts = [
        f"**{view.game_title}**",
        f"Ronde {max(1, view.round_no)}/{view.total_rounds}",
        view.phase_label,
    ]
    if view.alive_count:
        parts.append(f"{view.alive_count} masih hidup")
    st.caption(" · ".join(parts))


def question_block(view: RoomView, show_answer: bool = False, key: str = "q") -> None:
    q = view.question
    if q is None:
        return
    with st.container(border=True):
        st.markdown(f"### {q.prompt}")
        highlight = q.answer_index
        result = view.last_result
        if show_answer and result is not None and result.question.prompt == q.prompt:
            highlight = result.highlight_index
        for i, option in enumerate(q.options):
            prefix = "✅ " if show_answer and i == highlight else ""
            st.markdown(f"- {prefix}**{chr(65 + i)}.** {option}")
        if show_answer:
            if view.last_result is not None and view.last_result.question.prompt == q.prompt:
                total = max(1, sum(view.counts))
                st.caption("Sebaran jawaban: " + ", ".join(
                    f"{chr(65 + i)} {c} ({c * 100 // total}%)" for i, c in enumerate(view.counts)))
            if q.explanation:
                st.info(q.explanation)
            if result is not None and result.question.prompt == q.prompt and result.note:
                st.caption(result.note)


def panel_block(panel) -> None:
    """Judul + baris info panel peserta (game library versi solo)."""
    with st.container(border=True):
        if panel.title:
            st.markdown(f"### {panel.title}")
        for line in panel.lines:
            if line:
                st.markdown(line)


def board_block(view: RoomView) -> None:
    """Layar host untuk game library versi solo."""
    board = view.board
    if board is None:
        return
    with st.container(border=True):
        if board.title:
            st.markdown(f"### {board.title}")
        for line in board.lines:
            st.markdown(f"- {line}")


def result_block(view: RoomView) -> None:
    """Pembahasan ronde untuk game tanpa pilihan ganda."""
    result = view.last_result
    if result is None:
        return
    with st.container(border=True):
        if result.note:
            st.markdown(f"### {result.note}")
        for line in result.lines:
            st.markdown(f"- {line}")


def team_scores(view: RoomView) -> None:
    if view.has_teams and view.team_totals:
        st.markdown(" · ".join(f"**{name}** {total:g}" for name, total in view.team_totals))


def chip(text: str) -> str:
    return f"`{text}`"


def role_hint(mechanic: str) -> str:
    """Petunjuk singkat dari mekanik engine itu sendiri."""
    try:
        return mechanic_hint(mechanic)
    except ValueError:
        return ""


__all__ = ["MECHANIC_ICON", "fmt_clock", "qr_image", "game_card", "mechanic_label", "share_links",
           "missing_part_card", "missing_part_note", "player_roster", "scoreboard", "timer",
           "phase_bar", "question_block", "panel_block", "board_block", "result_block", "team_scores",
           "chip", "role_hint", "config", "MECHANIC_NAME"]
