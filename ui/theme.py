"""Tema tampilan ala game show, disamakan dengan app solo (ui/common.py repo ai-game-generator)."""
from __future__ import annotations

from html import escape

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;800&display=swap');
:root { --ink:#1B1035; --muted:#6B6385; --line:#E4DDF7; --brand:#46178F; --pink:#E21B3C; --blue:#1368CE;
        --gold:#D89E00; --green:#26890C; }
.block-container { padding-top: 1.4rem; max-width: 1150px; }
h1, h2, h3, .hero h1 { font-family: 'Baloo 2', system-ui, sans-serif; }
.hero { padding: 20px 22px; border-radius: 20px; color: #fff; margin-bottom: 14px; position: relative; overflow: hidden;
        background: radial-gradient(circle at 85% 20%, rgba(255,255,255,.18) 0 60px, transparent 61px),
                    linear-gradient(120deg, #46178F 0%, #864CBF 55%, #E21B3C 120%); box-shadow: 0 8px 24px rgba(70,23,143,.25); }
.hero h1 { color:#fff; margin:0; font-size: 1.9rem; letter-spacing:.5px; padding:0; }
.hero p { margin: 4px 0 0; opacity:.95; }
.pill { display:inline-block; padding:2px 10px; border-radius:999px; background:#EFEAFE; color:var(--brand);
        font-size:.78rem; font-weight:700; margin-right:4px; }
.muted { color: var(--muted); font-size:.9rem; }
.code { font-family:'Baloo 2', ui-monospace, monospace; font-size:2.6rem; font-weight:800; letter-spacing:.3rem;
        color:var(--brand); line-height:1; }
.gamechips { display:flex; gap:8px; flex-wrap:wrap; margin:6px 0 10px; }
.gamechips span { padding:6px 12px; border-radius:12px; color:#fff; font-weight:700; font-size:.9rem; }
.gamechips span:nth-child(1){background:var(--pink)} .gamechips span:nth-child(2){background:var(--blue)}
.gamechips span:nth-child(3){background:var(--gold)} .gamechips span:nth-child(4){background:var(--green)}
.gamechips span:nth-child(5){background:#864CBF} .gamechips span:nth-child(6){background:#333}
.step { font-weight:800; color:var(--brand); font-size:1.05rem; margin:8px 0 2px; }
div[data-testid="stLinkButton"] a[kind="primary"], .stButton button[kind="primary"] {
        background: var(--brand); border-color: var(--brand); font-weight:800; border-radius:12px; }
@media (max-width: 640px) { .block-container { padding-left:14px; padding-right:14px; } .code { font-size:2rem; } }
</style>
"""

LIBRARY_CHIPS = ("⚡ Kuis Kilat", "🤐 Tabu Kilat", "📻 Satu Frekuensi", "🎭 Undercover", "🌊 Gelombang Pikiran",
                 "🧪 Slot custom")


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title: str, sub: str) -> None:
    st.markdown(f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(sub)}</p></div>',
                unsafe_allow_html=True)


def game_chips() -> None:
    st.markdown('<div class="gamechips">' + "".join(f"<span>{escape(n)}</span>" for n in LIBRARY_CHIPS)
                + "</div>", unsafe_allow_html=True)


def step(text: str) -> None:
    st.markdown(f'<div class="step">{escape(text)}</div>', unsafe_allow_html=True)


def room_code(code: str) -> None:
    st.markdown(f'<div class="muted">KODE ROOM</div><div class="code">{escape(code)}</div>',
                unsafe_allow_html=True)
