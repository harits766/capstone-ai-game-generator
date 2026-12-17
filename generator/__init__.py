"""Bagian GenAI Engineer: chain pembuat soal, konten game, dan desainer game custom.

- retrieval.py    : potong dokumen jadi chunk + pilih chunk relevan + cek kutipan.
- questions.py    : QuestionChain (core.adapters.QuestionGenerator), soal kuis dari materi.
- game_content.py : konten khusus Tabu Kilat, Satu Frekuensi, Undercover, Gelombang Pikiran.
- custom_game.py  : CustomGameChain (core.adapters.CustomGameDesigner).
- offline.py      : cadangan tanpa LLM (soal isian dari kalimat dokumen, desain template).

Semua hasil LLM divalidasi dulu (ground truth): kutipan sumber harus benar-benar
ada di dokumen, format soal lolos contracts.Question, game custom lolos aturan kunci.
Tidak boleh import streamlit.
"""
