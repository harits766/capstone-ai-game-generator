"""Halaman Game Custom: satu slot game custom yang lolos aturan kunci.

Perancang otomatis dari ide bebas adalah bagian GenAI. Selama belum ada,
host bisa mengisi slot custom secara manual; validasi aturan kunci (4-7 aturan,
peran host + peserta, game dasar dari mekanik engine, aturan pendek tanpa kode/link)
tetap dijalankan app. Seperti versi solo, game dasar boleh salah satu dari 5 game library.
"""
from __future__ import annotations

import re

import streamlit as st

from core import config
from core.contracts import GameCard, validate_custom_game
from core.pending import PartUnavailable
from ui import components as C
from ui import state, theme


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "custom"


def _mechanic_options() -> list[str]:
    """5 game library dulu (seperti versi solo), lalu mekanik umum quiz/survival/kubu."""
    return list(config.LIBRARY_MECHANICS) + list(config.MECHANICS)


def fill_form(card: GameCard) -> None:
    """Isi form spesifikasi dengan hasil rancangan.

    Widget ber-key menyimpan nilainya sendiri di session_state, jadi argumen value=
    diabaikan setelah render pertama. Tanpa ini hasil AI tidak pernah tampil di form.
    """
    options = _mechanic_options()
    st.session_state["custom-mechanic"] = card.mechanic if card.mechanic in options else options[0]
    st.session_state["custom-title"] = card.title[: config.CUSTOM_GAME_MAX_TITLE_CHARS]
    st.session_state["custom-desc"] = (card.description or "")[:200]
    st.session_state["custom-rules"] = "\n".join(card.rules)


def _draft_card(draft: GameCard, source: str) -> None:
    with st.container(border=True):
        st.markdown(f"**✨ Hasil rancangan:** {draft.title} · {C.mechanic_label(draft.mechanic)}")
        if draft.description:
            st.caption(draft.description)
        for rule in draft.rules:
            st.markdown(f"- {rule}")
        if source:
            st.caption(f"Dirancang oleh: {source}. Sudah diisi ke form di bawah; cek, ubah kalau perlu, "
                       "lalu Simpan ke slot custom.")


def _form(draft: GameCard | None) -> None:
    options = _mechanic_options()
    if draft is not None and "custom-title" not in st.session_state:
        fill_form(draft)
    mechanic = st.selectbox(
        "Game dasar", options=options, key="custom-mechanic",
        format_func=C.mechanic_label,
    )
    title = st.text_input("Judul game", key="custom-title", max_chars=config.CUSTOM_GAME_MAX_TITLE_CHARS)
    description = st.text_input("Deskripsi singkat", key="custom-desc", max_chars=200)
    rules_text = st.text_area(
        f"Aturan (satu per baris, wajib {config.CUSTOM_GAME_MIN_RULES}"
        f"-{config.CUSTOM_GAME_MAX_RULES} aturan)",
        key="custom-rules", height=170,
    )
    rules = tuple(r.strip() for r in rules_text.splitlines() if r.strip())
    st.caption(
        f"{len(rules)} aturan terbaca · peran wajib host + peserta (otomatis disertakan)"
    )

    if not title.strip():
        st.info("Isi judul dulu untuk memeriksa aturan kunci.")
        return
    card = GameCard(
        game_id=f"custom-{_slug(title)}", title=title.strip(), mechanic=mechanic,
        description=description.strip() or title.strip(), rules=rules,
        roles=("host", "peserta"), is_custom=True, tags=("custom",),
    )
    problems = validate_custom_game(card)
    for problem in problems:
        st.warning(problem)
    if st.button("Simpan ke slot custom", key="custom-save", type="primary",
                 disabled=bool(problems), width="stretch"):
        state.get_custom_slot().set(card)
        st.success(f"Game custom '{card.title}' tersimpan di slot custom.")
        st.rerun()


def render(services) -> None:
    theme.hero("🧪 Game Custom (slot ke-6)",
               "Rancang game sendiri (atau minta AI) di atas salah satu mesin game. Wajib lolos aturan kunci, "
               "lalu masuk slot custom dan bisa dibuka di Buat Manual.")
    with st.expander("📏 Aturan kunci"):
        st.markdown(
            f"- {config.CUSTOM_GAME_MIN_RULES}-{config.CUSTOM_GAME_MAX_RULES} aturan main, maks "
            f"{config.CUSTOM_GAME_MAX_RULE_CHARS} karakter/aturan, tanpa link atau kode\n"
            "- Wajib ada peran **host** dan **peserta**\n"
            "- Game dasar: Kuis Kilat, Tabu Kilat, Satu Frekuensi, Undercover, Gelombang Pikiran "
            "(atau quiz/survival/kubu)\n"
            f"- Pemain {config.MIN_PLAYERS}-{config.MAX_PLAYERS}, ronde {config.MIN_ROUNDS}-{config.MAX_ROUNDS}, "
            f"{config.MIN_SECONDS_PER_ROUND}-{config.MAX_SECONDS_PER_ROUND} dtk/ronde, total maks "
            f"{config.MAX_SESSION_SECONDS // 60} menit"
        )

    slot = state.get_custom_slot().card
    if slot is not None:
        with st.container(border=True):
            st.markdown(f"**Slot custom sekarang:** {slot.title} · {slot.mechanic}")
            for rule in slot.rules:
                st.markdown(f"- {rule}")
            if st.button("Kosongkan slot", key="custom-clear"):
                state.get_custom_slot().clear()
                st.rerun()

    draft: GameCard | None = st.session_state.get("custom-draft")
    if not services.has("designer"):
        C.missing_part_card(services.missing_part("designer"),
                            what="Perancang game custom otomatis")
        st.markdown(
            "Sementara ini isi spesifikasinya sendiri di bawah. App memeriksa aturan kunci "
            "yang sama seperti nanti: jumlah aturan, peran wajib, dan mekanik engine."
        )
    else:
        idea = st.text_area("Ide game", key="custom-idea", height=120,
                            placeholder="Kuis bank sampah dengan satu penyusup.")
        if st.button("Rancang game", key="custom-design", type="primary", width="stretch",
                     disabled=not idea.strip()):
            try:
                with st.spinner("AI lagi ngerancang game dari idemu... (bisa sampai ±30 detik)"):
                    draft = services.designer.design(idea)
                st.session_state["custom-draft"] = draft
                st.session_state["custom-draft-source"] = getattr(services.designer, "last_source", "")
                fill_form(draft)
            except PartUnavailable as exc:
                C.missing_part_card(exc.missing, what="Perancang game custom otomatis")
            except Exception:
                st.error(
                    "Perancang game yang tersambung gagal memproses ide itu. "
                    "Isi manual di bawah, atau laporkan ke pemilik modul (lihat MISSING.md)."
                )
        if draft is not None:
            _draft_card(draft, st.session_state.get("custom-draft-source", ""))

    st.divider()
    st.markdown("#### Spesifikasi game custom")
    _form(draft)
