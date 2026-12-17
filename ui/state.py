"""State global Streamlit: store room, layanan (adapter), dan helper URL.

Satu proses Streamlit Cloud = satu RoomStore di st.cache_resource.
"""
from __future__ import annotations

import streamlit as st

from core.adapters import Services, build_services
from core.contracts import GameCard
from core.pending import MissingPart, PartUnavailable
from engine.catalog import engine_cards
from engine.store import RoomStore


@st.cache_resource(show_spinner=False)
def get_store() -> RoomStore:
    return RoomStore()


def _secrets_dict() -> dict[str, str]:
    try:
        return {k: str(v) for k, v in st.secrets.items()}
    except Exception:  # tanpa secrets.toml Streamlit melempar error
        return {}


@st.cache_resource(show_spinner=False)
def get_feedback_store():
    """Feedback peserta & host (lokal + branch `data` GitHub bila GITHUB_TOKEN diisi)."""
    from core.feedback import FeedbackStore

    return FeedbackStore(_secrets_dict())


@st.cache_resource(show_spinner=False)
def get_services() -> Services:
    services = build_services(_secrets_dict())
    if services.has("ranker") and hasattr(services.ranker, "feedback_source"):
        # Feedback pengguna ikut menggeser ranking ML (models/feedback.py).
        services.ranker.feedback_source = get_feedback_store().frame
    return services


def recommendation_rank(game_id: str) -> int:
    """Peringkat game di ranking ML sekarang (0 bila ranker belum ada / game custom)."""
    services = get_services()
    if not services.has("ranker") or not hasattr(services.ranker, "rank"):
        return 0
    try:
        return next((it["rank"] for it in services.ranker.rank() if it["game_id"] == game_id), 0)
    except Exception:
        return 0


class CustomSlot:
    """Satu slot game custom (Project Plan: katalog + 1 slot custom)."""

    def __init__(self) -> None:
        self.card: GameCard | None = None

    def set(self, card: GameCard) -> None:
        self.card = card

    def clear(self) -> None:
        self.card = None


@st.cache_resource(show_spinner=False)
def get_custom_slot() -> CustomSlot:
    return CustomSlot()


def library_games():
    """5 game library dari katalog Data Engineer (data_engineering/catalog)."""
    from engine.library import load_library

    return load_library()


def catalog_games() -> tuple[list[GameCard], MissingPart | None]:
    """Katalog game dari PM. Kosong selama adapter katalog belum tersedia."""
    services = get_services()
    if not services.has("catalog"):
        return [], services.missing_part("catalog")
    try:
        return list(services.catalog.games()), None
    except PartUnavailable as exc:
        return [], exc.missing


def ranked_games(n: int = 5) -> tuple[list[GameCard], MissingPart | None]:
    """Ranking Top-N dari ML. Kosong selama model belum tersedia."""
    services = get_services()
    if not services.has("ranker"):
        return [], services.missing_part("ranker")
    try:
        return list(services.ranker.top_games(None, n)), None
    except PartUnavailable as exc:
        return [], exc.missing


def playable_games() -> list[GameCard]:
    """Yang benar-benar bisa dimainkan sekarang.

    Urutan: katalog PM bila sudah ada, lalu mekanik engine milik App Developer,
    lalu slot game custom bila host sudah mengisinya. Tidak ada game karangan.
    """
    cards: list[GameCard] = []
    custom = get_custom_slot().card
    if custom is not None:
        cards.append(custom)
    catalog, _ = catalog_games()
    cards.extend(catalog)
    known = {c.game_id for c in cards}
    cards.extend(card for card in engine_cards() if card.game_id not in known)
    return cards


def find_game(game_id: str) -> GameCard | None:
    for card in playable_games():
        if card.game_id == game_id:
            return card
    return None


# ------------------------------------------------------------------ URL
def app_base_url() -> str:
    url = ""
    try:
        url = str(st.context.url or "")
    except Exception:
        url = ""
    if not url:
        url = _secrets_dict().get("APP_BASE_URL", "")
    if not url:
        url = "http://localhost:8501"
    return url.split("?")[0].rstrip("/")


def room_url(code: str) -> str:
    return f"{app_base_url()}/?room={code}"


def host_url(code: str, token: str) -> str:
    return f"{app_base_url()}/?room={code}&host={token}"


def param(key: str) -> str | None:
    try:
        value = st.query_params.get(key)
    except Exception:
        return None
    if isinstance(value, list):
        value = value[0] if value else None
    return str(value) if value else None


def set_param(key: str, value: str | None) -> None:
    try:
        if value is None:
            if key in st.query_params:
                del st.query_params[key]
        else:
            st.query_params[key] = value
    except Exception:
        pass


def clear_room_params() -> None:
    for key in ("room", "host", "pid"):
        set_param(key, None)


def go_page(page: str | None = None) -> None:
    """Keluar dari tampilan room ke halaman app (default: chatbot Buat Game).

    Room tetap jalan di server; host bisa balik lewat tombol 'Room aktif' di sidebar.
    """
    clear_room_params()
    if page:
        st.session_state["nav"] = page


def hosted_rooms() -> list[tuple[str, str]]:
    """Room yang dibuka host di sesi browser ini: (kode, token)."""
    out = []
    for key, token in st.session_state.items():
        if isinstance(key, str) and key.startswith("host-token-") and token:
            out.append((key.removeprefix("host-token-"), token))
    return sorted(out)
