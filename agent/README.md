# Bagian GenAI Engineer — `core/llm/`, `generator/`, `agent/`

Semua disambung ke app lewat `integrations.py` → `build_overrides()`:

| Kunci | Implementasi | Tanpa API key / LLM gagal |
|---|---|---|
| `reader` | `core/llm/document.py` → `DocumentParser` (PDF, DOCX, TXT/MD) | sama (tidak butuh LLM) |
| `questions` | `generator/questions.py` → `QuestionChain` | soal isian dari kalimat materi |
| `designer` | `generator/custom_game.py` → `CustomGameChain` | template dari aturan mekanik engine |
| `agent` | `agent/game_master.py` → `GameMaster` | `agent/planner.py` → `OfflinePlanner` |

## Alur Game Master

```
pesan host ─► GameMaster.reply()
               ├─ ada model? ─ya─► LangChain create_agent + 7 tool ──┐
               │                  (Gemini → Gemini lite → OpenAI)    │
               └─ tidak / gagal ─► OfflinePlanner (aturan) ──────────┤
                                                                     ▼
                         GameMasterSession (agent/session.py): 7 tool yang sama
   1 atur_profil_acara   2 rekomendasi_game (ML)   3 cek_tren (data DE + ML)
   4 baca_dokumen        5 buat_soal               6 rancang_game_custom
   7 siapkan_room → RoomSpec → app menampilkan tombol "Buka room sekarang"
```

Agent tidak pernah membuka room sendiri; app yang memanggil `RoomStore.create_room()`
dan memvalidasi batas sistem (2-30 peserta, 3-15 ronde, 10-120 detik, maks 60 menit).

## Soal & konten (ground truth)

- **Kuis Kilat:** retrieval chunk materi yang relevan dengan topik → LLM output
  terstruktur (`SoalBatch`) → tiap soal wajib membawa `source_quote` yang **dicek
  benar-benar ada di dokumen** (`retrieval.quote_in_document`). Soal karangan dibuang;
  kekurangan diisi soal isian dari kalimat materi. Laporan ada di `QuestionChain.last_report`.
- **Tabu Kilat, Satu Frekuensi, Undercover, Gelombang Pikiran:** `GameContentChain`
  membuat konten sesuai tema acara, divalidasi format per game (mis. kata warga
  Undercover harus ada di pilihan), kekurangan diisi bank konten `engine/content/`.
- **Game custom:** hasil LLM dicek `validate_custom_game`; gagal → LLM diminta
  memperbaiki sekali dengan daftar pelanggarannya.

## Pengaman API key & biaya (`core/llm/client.py`)

- Key hanya dibaca dari `st.secrets` (dioper integrations), tidak ditulis ke log/UI.
- Gemini gratis dulu; OpenAI cadangan dibatasi `OPENAI_DAILY_CALLS` (default 150/hari).
- Model yang kena 429 didinginkan 60 detik; timeout 45 detik; maks 4096 token keluaran.
- Agent: maks 8 panggilan model & 10 tool per pesan, `siapkan_room` dan
  `rancang_game_custom` maks 1x per pesan.

## Test

```bash
pytest -q tests/test_genai.py   # tanpa API: router palsu + chat model palsu
```
Belum diuji dengan key Gemini/OpenAI asli di repo ini: isi secrets lalu coba halaman Chat.
