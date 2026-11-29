"""Pembungkus LLM: Gemini utama, OpenAI cadangan, mode offline tanpa key.

Pemilik: GenAI Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

def get_chat_model():
    """Balikin chat model LangChain, atau None kalau nggak ada key (mode offline)."""
    raise NotImplementedError("TODO(GenAI Engineer)")
