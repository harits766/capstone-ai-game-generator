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
from ui import state, theme

_HISTORY = "chat_history"
_EXAMPLES = (
    "Kajian 15 orang, 30 menit, topik literasi digital",
    "Arisan keluarga 12 orang, 20 menit, bikin yang seru",
    "Game apa yang lagi rame minggu ini?",
    "Bikin ide game baru buat kelas 30 siswa",
)


def _material(services) -> str:
    """Langkah 1 seperti app solo: materi sendiri (upload / tempel teks) atau ide dari sistem."""
    theme.step("1 · Kontennya mau dari mana?")
    src = st.segmented_control("Sumber konten", ["📄 Materi sendiri", "💡 Ide dari sistem"],
                               default="💡 Ide dari sistem", key="chat-src", label_visibility="collapsed")
    if src != "📄 Materi sendiri":
        st.session_state.pop("chat-document-text", None)
        st.caption("Tulis aja topik/ide acaranya di chat. Game Master yang nyari game dan bikin kontennya.")
        return ""
    col_up, col_txt = st.columns([3, 2])
    with col_up:
        text = _document_upload(services)
    with col_txt:
        pasted = st.text_area("...atau tempel teks materi", height=110, key="chat-doc-paste",
                              max_chars=20_000)
        if st.button("Pakai teks", key="chat-doc-use", width="stretch") and pasted.strip():
            st.session_state["chat-document-text"] = pasted.strip()
            text = pasted.strip()
    if text:
        cols = st.columns([4, 1])
        cols[0].success(f"📄 Materi siap · {len(text):,} karakter")
        if cols[1].button("Hapus", key="chat-doc-clear", width="stretch"):
            st.session_state.pop("chat-document-text", None)
            st.rerun()
    else:
        st.caption("Belum ada materi. Upload atau tempel dulu, nanti soalnya dibikin dari situ.")
    return text


def _quick_form(services, document_text: str, profile: EventProfile) -> None:
    """Form cepat tanpa chat (seperti app solo): parameter acara -> Game Master siapkan room."""
    with st.form("chat-quick"):
        c1, c2, c3 = st.columns(3)
        players = c1.number_input("Jumlah pemain", 2, 30, 12)
        duration = c2.selectbox("Durasi main (menit)", [10, 15, 20, 30, 45, 60], index=2)
        event = c3.selectbox("Jenis acara", ["kajian", "kelas", "sosialisasi", "arisan"])
        topic = st.text_input("Topik (opsional)", placeholder="mis. literasi digital")
        go = st.form_submit_button("Cari game & siapkan room", type="primary", width="stretch")
    if go:
        msg = f"{event} {players} orang, {duration} menit" + (f", topik {topic}" if topic.strip() else "")
        _ask(services, msg, document_text, profile)


STEP_LABELS = {
    "guardrail": "🛡️ Cek guardrail: topiknya soal game & aman?",
    "llm": "🤖 Game Master (LLM) mikir dan milih tool",
    "planner": "🧭 Pakai planner cadangan (tanpa LLM)",
    "fallback": "⚠️ LLM lagi gagal, pindah ke planner cadangan",
    "atur_profil_acara": "📝 Catat profil acara (orang, durasi, jenis)",
    "rekomendasi_game": "📊 Ranking game dari model ML + feedback",
    "cek_tren": "📈 Cek tren game minggu ini",
    "baca_dokumen": "📄 Baca materi yang diunggah",
    "buat_soal": "✍️ Bikin soal / konten game",
    "rancang_game_custom": "🧩 Rancang game custom",
    "siapkan_room": "🚪 Siapkan room",
}


def step_label(name: str) -> str:
    return STEP_LABELS.get(name, f"🔧 {name}")


def _status_listener(status, steps: list[str]):
    """Callback on_step agent: tulis langkah ke kotak status, juga dari thread tool LangChain."""
    import threading

    try:
        from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
        ctx = get_script_run_ctx()
    except Exception:  # streamlit versi lain
        add_script_run_ctx, ctx = None, None

    def on_step(name: str) -> None:
        label = step_label(name)
        steps.append(label)
        if ctx is not None and add_script_run_ctx is not None:
            add_script_run_ctx(threading.current_thread(), ctx)
        status.write(label)
        status.update(label=f"{label}...")

    return on_step


def _call_agent(agent, message, history, document_text, profile, on_step):
    """Panggil agent dengan argumen tambahan yang didukung (adapter lama tanpa ai_log/on_step)."""
    import inspect

    kwargs = {}
    try:
        params = inspect.signature(agent.reply).parameters
    except (TypeError, ValueError):
        params = {}
    if "ai_log" in params:
        kwargs["ai_log"] = st.session_state.setdefault("ai-log", [])
    if "on_step" in params:
        kwargs["on_step"] = on_step
    return agent.reply(message, history, document_text, profile, **kwargs)


def _ask(services, message: str, document_text: str, profile: EventProfile) -> None:
    """Prompt langsung tampil, lalu status proses agent, lalu jawaban."""
    history: list[dict] = st.session_state.setdefault(_HISTORY, [])
    history.append({"role": "user", "content": message})
    with st.chat_message("user"):
        st.markdown(message)
    steps: list[str] = []
    with st.chat_message("assistant"):
        status = st.status("Game Master lagi mikir...", expanded=True)
        try:
            reply = _call_agent(services.agent, message, history, document_text, profile,
                                _status_listener(status, steps))
        except PartUnavailable as exc:
            status.update(label="Game Master belum tersedia", state="error")
            C.missing_part_card(exc.missing, what="Game Master")
            return
        except Exception:
            status.update(label="Gagal menjawab", state="error")
            st.error(
                "Agent yang tersambung gagal menjawab. Pesanmu tidak hilang; coba lagi, "
                "atau laporkan ke pemilik modul agent (lihat MISSING.md)."
            )
            return
        status.update(label=f"Selesai · {len(steps)} langkah", state="complete", expanded=False)
    history.append({"role": "assistant", "content": reply.text, "steps": steps})
    st.session_state[_HISTORY] = history
    st.session_state["last-reply"] = reply
    st.rerun()


def _show_message(msg: dict) -> None:
    with st.chat_message(msg["role"]):
        steps = msg.get("steps") or []
        if steps:
            with st.expander(f"🔎 Proses Game Master · {len(steps)} langkah"):
                for i, label in enumerate(steps, 1):
                    st.markdown(f"{i}. {label}")
        st.markdown(msg["content"])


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
    theme.hero("🎲 AI Game Generator",
               "Cerita acaranya, kasih materi kalau ada. Game Master milih game yang lagi naik daun, "
               "bikin kontennya, terus buka room buat HP peserta.")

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

    document_text = _material(services)
    profile: EventProfile = st.session_state.get("profile", EventProfile())
    theme.step("2 · Ceritain acaranya ke Game Master")

    history: list[dict] = st.session_state.setdefault(_HISTORY, [])
    if not history:
        cols = st.columns(2)
        for i, example in enumerate(_EXAMPLES):
            if cols[i % 2].button(example, key=f"chat-ex-{i}", width="stretch"):
                _ask(services, example, document_text, profile)
    for msg in history:
        _show_message(msg)

    message = st.chat_input("Contoh: kajian 20 orang, 25 menit, materi di dokumen", max_chars=1000)
    if message:
        _ask(services, message, document_text, profile)
    if history and st.button("Mulai chat baru", key="chat-reset"):
        st.session_state[_HISTORY] = []
        st.session_state.pop("last-reply", None)
        st.rerun()
    with st.expander("⚡ Ga mau chat? Pakai form cepat"):
        _quick_form(services, document_text, profile)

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
