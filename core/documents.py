"""Parsing dokumen materi (PDF/DOCX/TXT) dan pencarian potongan relevan.

Pemilik: GenAI Engineer
Lihat project plan bagian 4 untuk detail job desk.
"""
from __future__ import annotations

from core.config import MAX_DOC_CHARS  # noqa: F401


def read_document(filename: str, data: bytes) -> str:
    raise NotImplementedError("TODO(GenAI Engineer): pypdf, python-docx, txt")


def top_chunks(text: str, query: str, k: int = 4) -> list[str]:
    raise NotImplementedError("TODO(GenAI Engineer): TF-IDF retrieval")
