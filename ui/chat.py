"""Halaman Chat dengan agent Game Master.

Agent, chain pembuat soal, dan parser dokumen adalah bagian GenAI. Selama
modulnya belum ada, halaman ini menampilkan status dan mengarahkan host ke
halaman Buat Manual yang memakai engine room milik App Developer.
"""
from __future__ import annotations

import streamlit as st

from core.adapters import load_document
from core.contracts import EventProfile, ValidationError
from core.pending import PartUnavailable
from ui import components as C
from ui import state

_HISTORY = "chat_history"


def _document_upload(services) -> str:
    """Unggah dokumen. Batas 5 MB milik App Developer tetap berlaku."""
    uploaded = st.file_uploader(
        "Dokumen materi (PDF/DOCX/TXT, maks 5 MB)", key="chat-doc",
        type=["pdf", "docx", "txt", "md"],
        disabled=not services.has("reader"),
    )
    if not services.has("reader"):
        C.missing_part_note(services.missing_part("reader"))
        return ""
    if uploaded is None:
        return st.session_state.get("chat-document-text", "")
    try:
        result = load_document(services.reader, uploaded.getvalue(), uploaded.name)
    except ValidationError as exc:
        st.error(str(exc))
        return st.session_state.get("chat-document-text", "")
    except PartUnavailable as exc:
        C.missing_part_card(exc.missing, what="Parser dokumen")
        return ""
    except Exception:
        st.error(
            "Dokumen tidak bisa dibaca oleh parser yang tersambung. "
            "Coba file lain, atau laporkan ke pemilik modul parser (lihat MISSING.md)."
        )
        return st.session_state.get("chat-document-text", "")
    st.session_state["chat-document-text"] = result.text
    st.success(f"Dokumen terbaca: {len(result.text)} karakter")
    if result.truncated:
        st.warning(
            f"Dokumen {result.original_chars} karakter, dipotong ke 20.000 karakter "
            "sesuai batas sistem."
        )
    return result.text


def _agent_unavailable(services) -> None:
    C.missing_part_card(services.missing_part("agent"), what="Game Master")
    st.markdown(
        "Yang **sudah** bisa dipakai sekarang tanpa agent: halaman "
        "**Buat Manual** untuk membuka room dengan mekanik engine, soal yang kamu "
        "tulis sendiri, QR dan timer untuk peserta di HP."
    )
    for name in ("questions", "reader"):
        part = services.missing_part(name)
        if part is not None:
            st.caption(
                f"Ikut tertahan: {part.title} ({part.paths_text}, {part.owner})."
            )
    st.caption(
        "App sengaja tidak menjawab dengan planner tiruan: rekomendasi game dan soal "
        "otomatis adalah hasil kerja bagian ML dan GenAI, bukan bagian App Developer."
    )


def _open_room(spec) -> None:
    try:
        room = state.get_store().create_room(spec)
    except ValidationError as exc:
        st.error(str(exc))
        return
    st.session_state[f"host-token-{room.code}"] = room.host_token
    state.set_param("room", room.code)
    state.set_param("host", room.host_token)
    st.rerun()


def render(services) -> None:
    st.title("💬 Game Master")

    if not services.has("agent"):
        st.caption("Status bagian GenAI di halaman ini.")
        _agent_unavailable(services)
        st.divider()
        st.markdown("#### Dokumen materi")
        st.caption(
            "Dokumen bisa disimpan di sini begitu parser tersedia; batas 5 MB dan "
            "20.000 karakter sudah dijalankan oleh app."
        )
        _document_upload(services)
        return

    st.caption("Ceritakan acaramu. Agent memilih game dan menyiapkan soal dari dokumen.")
    document_text = _document_upload(services)
    profile: EventProfile = st.session_state.get("profile", EventProfile())

    history: list[dict[str, str]] = st.session_state.setdefault(_HISTORY, [])
    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    message = st.chat_input("Contoh: kajian 20 orang, 25 menit, materi di dokumen", max_chars=1000)
    if message:
        history.append({"role": "user", "content": message})
        with st.chat_message("user"):
            st.markdown(message)
        try:
            try:
                reply = services.agent.reply(message, history, document_text, profile,
                                             ai_log=st.session_state.setdefault("ai-log", []))
            except TypeError:  # adapter lama tanpa kuota per sesi
                reply = services.agent.reply(message, history, document_text, profile)
        except PartUnavailable as exc:
            C.missing_part_card(exc.missing, what="Game Master")
            return
        except Exception:
            st.error(
                "Agent yang tersambung gagal menjawab. Pesanmu tidak hilang; coba lagi, "
                "atau laporkan ke pemilik modul agent (lihat MISSING.md)."
            )
            return
        history.append({"role": "assistant", "content": reply.text})
        st.session_state[_HISTORY] = history
        st.session_state["last-reply"] = reply
        with st.chat_message("assistant"):
            st.markdown(reply.text)

    reply = st.session_state.get("last-reply")
    if reply is None:
        st.info("Belum ada percakapan. Tulis di kolom chat di bawah.")
        return
    if reply.tool_calls:
        st.caption("Tool: " + " → ".join(dict.fromkeys(reply.tool_calls)))
    if reply.room_spec is not None:
        with st.container(border=True):
            spec = reply.room_spec
            st.markdown(
                f"**Siap dibuka:** {spec.game.title} · {spec.rounds} ronde · "
                f"{spec.seconds_per_round} detik/ronde · maks {spec.max_players} peserta"
            )
            if st.button("Buka room sekarang", key="chat-open-room", type="primary",
                         width="stretch"):
                _open_room(spec)
    for card in reply.games:
        C.game_card(card)
