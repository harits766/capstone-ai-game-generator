"""Parser dokumen materi: PDF, DOCX, TXT/MD -> teks polos.

Batas 5 MB dan 20.000 karakter dijalankan app di core.adapters.load_document(),
jadi parser ini cukup mengubah bytes jadi teks. Tidak boleh import streamlit.
"""
from __future__ import annotations

import io
import re


class DocumentParser:
    """Implementasi core.adapters.DocumentReader."""

    def read(self, data: bytes, filename: str) -> str:
        name = (filename or "").lower()
        if name.endswith(".pdf"):
            text = self._pdf(data)
        elif name.endswith(".docx"):
            text = self._docx(data)
        else:
            text = self._text(data)
        return clean_text(text)

    @staticmethod
    def _pdf(data: bytes) -> str:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    @staticmethod
    def _docx(data: bytes) -> str:
        from docx import Document

        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)

    @staticmethod
    def _text(data: bytes) -> str:
        for enc in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="ignore")


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
