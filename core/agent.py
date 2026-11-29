"""Agent LangChain Game Master + 7 tools.

Pemilik: GenAI Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

TOOLS = [
    "get_trends", "recommend_games", "read_document", "design_custom_game",
    "validate_custom_game", "register_custom_game", "create_room",
]


def chat(message: str, history: list[dict]) -> str:
    """Agent cuma boleh jawab dari hasil tools (angka dan link nggak boleh dikarang)."""
    raise NotImplementedError("TODO(GenAI Engineer)")
