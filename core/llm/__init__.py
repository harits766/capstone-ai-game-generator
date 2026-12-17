"""Bagian GenAI Engineer: akses LLM (Gemini utama, OpenAI cadangan) dan parser dokumen.

- client.py   : LLMRouter, satu pintu ke model LangChain dengan fallback, batas
                harian OpenAI, dan cooldown model yang kena rate limit.
- document.py : DocumentParser, PDF/DOCX/TXT -> teks polos.

LangChain hanya di-import saat benar-benar dipanggil, jadi app tetap jalan
tanpa API key. Tidak boleh import streamlit.
"""
