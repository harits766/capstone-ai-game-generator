"""Retrieval ringan tanpa embedding: chunk dokumen + skor kata kunci + cek kutipan.

Dokumen dibatasi 20.000 karakter oleh app, jadi cukup memilih beberapa chunk
paling relevan dengan topik (TF sederhana) tanpa vector store.
"""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

CHUNK_CHARS = 1200
STOPWORDS = set("""yang dan di ke dari untuk dengan pada adalah ini itu atau dalam tidak akan juga
sebagai oleh karena agar bisa dapat ada para kita kami mereka saya kamu anda lebih sudah telah
the of and to in is are for on with as by be this that it an or at from""".split())


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zA-ZÀ-ÿ0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2]


def split_chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Potong per paragraf, gabung sampai ±size karakter."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 > size and cur:
            chunks.append(cur)
            cur = ""
        while len(p) > size:  # paragraf sangat panjang
            chunks.append(p[:size])
            p = p[size:]
        cur = f"{cur}\n{p}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def top_chunks(text: str, query: str = "", k: int = 6) -> list[str]:
    """k chunk paling relevan dengan query; tanpa query, sebar merata di seluruh dokumen."""
    chunks = split_chunks(text)
    if len(chunks) <= k:
        return chunks
    q = Counter(words(query))
    if not q:
        step = len(chunks) / k
        return [chunks[int(i * step)] for i in range(k)]
    scored = []
    for i, c in enumerate(chunks):
        cw = Counter(words(c))
        scored.append((sum(min(cw[w], 3) * n for w, n in q.items()), -i, c))
    best = sorted(scored, reverse=True)[:k]
    return [c for _, _, c in sorted(best, key=lambda x: -x[1])]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s.lower())).strip()


def quote_in_document(quote: str, text: str, threshold: float = 0.85) -> bool:
    """True bila kutipan (hampir) persis ada di dokumen. Dipakai untuk menolak soal karangan."""
    q, t = _norm(quote), _norm(text)
    if len(q) < 12:
        return False
    if q in t:
        return True
    # toleransi kecil untuk perbedaan tanda baca / spasi dari PDF
    n = len(q)
    best = 0.0
    anchor = q[:20]
    starts = [m.start() for m in re.finditer(re.escape(anchor[:8]), t)] or range(0, max(1, len(t) - n), max(1, n // 4))
    for s in list(starts)[:400]:
        best = max(best, SequenceMatcher(None, q, t[s:s + n + 10]).ratio())
        if best >= threshold:
            return True
    return False
