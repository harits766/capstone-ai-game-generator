# MISSING.md — isi kosong yang siap diisi

Daftar bagian yang **belum ada** di repo ini, per peran. Bagian App Developer
(Rhama) sudah jalan: engine room, router `app.py`, tampilan host dan peserta di
HP dengan QR dan timer, batas sistem, room store, dan persiapan deploy.

App **tidak** mengisi kekurangan ini dengan data tiruan. Setiap kemampuan milik
peran lain diwakili adapter kosong di [core/pending.py](core/pending.py); selama
belum disambungkan, UI menampilkan status "belum tersedia" beserta pemilik, file
yang ditunggu, dan langkah berikutnya.

Sumber kebenaran daftar ini ada di kode: `core/pending.py` → `MISSING_PARTS`.
Teks status di UI dan tabel di bawah berasal dari entri yang sama.

## Cara menyambungkan (berlaku untuk semua peran)

Buat satu file `integrations.py` di root repo:

```python
# integrations.py
def build_overrides(keys: dict) -> dict:
    """keys berisi isi st.secrets (mis. GEMINI_API_KEY, OPENAI_API_KEY)."""
    return {
        # "agent":     AgentGameMaster(keys),    # Aisyah
        # "questions": ChainPembuatSoal(keys),   # Aisyah
        # "reader":    ParserDokumen(),          # Aisyah
        # "designer":  ChainDesainerGame(keys),  # Aisyah
        # "ranker":    RankerLibrary(),          # Raja
        # "trends":    SumberTren(),             # Harits
        # "catalog":   KatalogGame(),            # Okta
    }
```

Kunci yang tidak dikembalikan tetap berstatus belum tersedia. Tidak ada kode UI
yang perlu diubah: halaman memeriksa `services.has("<kunci>")` dan langsung
memakai implementasi begitu kuncinya ada.

Tipe data yang dipakai ada di [core/contracts.py](core/contracts.py):
`Question`, `GameCard`, `RoomSpec`, `AgentReply`, `EventProfile`.

---

## Aisyah — GenAI Engineer

### 1. Agent Game Master → `agent`

> **Status: SELESAI (branch `genai-engineer`).** `agent/game_master.py` → `GameMaster` (cadangan `agent/planner.py`), disambung di `integrations.py`.
> Rincian: [agent/README.md](agent/README.md).
- **File/modul yang harus dibuat:** `core/llm/`, `agent/`
- **Adapter:** `core.adapters.GameMasterAgent -> build_overrides()['agent']`
- **Bentuk data:** objek dengan
  `reply(message: str, history: list[dict], document_text: str, profile: EventProfile) -> AgentReply`.
  `AgentReply(text, games: list[GameCard], room_spec: RoomSpec | None, tool_calls: list[str])`.
  Isi `room_spec` hanya kalau agent sudah siap membuka room; app yang memanggil
  `RoomStore.create_room()` dan memvalidasi batas sistem.
- **Yang tertahan:** halaman Chat (sekarang hanya menampilkan status).
- **Langkah:** buat agent LangChain + 7 tools, daftarkan di `integrations.py`.

### 2. Chain pembuat soal → `questions`

> **Status: SELESAI (branch `genai-engineer`).** `generator/questions.py` → `QuestionChain`, disambung di `integrations.py`.
> Rincian: [agent/README.md](agent/README.md).
- **File/modul:** `generator/`
- **Adapter:** `core.adapters.QuestionGenerator -> build_overrides()['questions']`
- **Bentuk data:** `generate(text: str, n: int, topic: str) -> list[Question]`.
  `Question(prompt, options (2–6, tidak boleh kembar), answer_index, explanation, source)`.
  `source` wajib berisi potongan dokumen asal supaya bisa diaudit.
- **Yang tertahan:** pilihan "Soal otomatis dari dokumen" di halaman Buat Manual.
- **Catatan:** app sudah membungkusnya dengan cache 30 menit
  (`CachedQuestionGenerator`) dan menjepit `n` ke 3–15 ronde.

### 3. Parser dokumen → `reader`

> **Status: SELESAI (branch `genai-engineer`).** `core/llm/document.py` → `DocumentParser`, disambung di `integrations.py`.
> Rincian: [agent/README.md](agent/README.md).
- **File/modul:** `core/llm/document.py`
- **Adapter:** `core.adapters.DocumentReader -> build_overrides()['reader']`
- **Bentuk data:** `read(data: bytes, filename: str) -> str` (teks polos).
- **Yang tertahan:** unggah dokumen di halaman Chat dan Buat Manual.
- **Catatan:** batas 5 MB dan 20.000 karakter sudah dijalankan app di
  `core.adapters.load_document()`; parser tidak perlu mengurusnya.

### 4. Chain desainer game custom → `designer`

> **Status: SELESAI (branch `genai-engineer`).** `generator/custom_game.py` → `CustomGameChain`, disambung di `integrations.py`.
> Rincian: [agent/README.md](agent/README.md).
- **File/modul:** `generator/custom_game.py`
- **Adapter:** `core.adapters.CustomGameDesigner -> build_overrides()['designer']`
- **Bentuk data:** `design(idea: str) -> GameCard` dengan `is_custom=True`,
  4–7 aturan, dan mekanik salah satu dari 5 mekanik engine.
- **Yang tertahan:** tombol "Rancang game" di halaman Game Custom. Host masih
  bisa mengisi slot custom secara manual; validasi aturan kunci tetap jalan.

---

## Raja Rafli — ML Engineer

### 5. Ranking library (5 game) dan metrik model → `ranker`

> **Status: SELESAI (branch `ml-engineer`).** `models/ranker.py` → `LibraryRanker`, disambung di
> `integrations.py`. Cara latih ulang dan rincian model ada di [models/README.md](models/README.md).
- **File/modul:** `models/`
- **Adapter:** `core.adapters.GameRanker -> build_overrides()['ranker']`
- **Bentuk data:**
  - `top_games(profile: EventProfile | None, n: int) -> list[GameCard]`
    dengan `score` 0..1 dan `trend_delta`.
  - `model_report() -> dict`:
    ```json
    {
      "trend_model": {
        "models": [{"model": "...", "MAE": 0.0, "akurasi_arah": 0.0}],
        "precision_at_10": 0.0
      },
      "appeal_model": {"ROC-AUC": 0.0, "data": "BoardGameGeek"},
      "updated": "YYYY-MM-DD"
    }
    ```
- **Yang tertahan:** halaman Model seluruhnya, skor ranking di halaman Tren.
- **Langkah:** latih model tren + model daya tarik, simpan di `models/`,
  ekspos skor library.

---

## Harits — Data Engineer

### 6. Data tren minat game → `trends`
- **File/modul:** `data/real/`
- **Adapter:** `core.adapters.TrendSource -> build_overrides()['trends']`
- **Bentuk data:** `weekly_series() -> dict[str, list[tuple[str, float]]]`,
  yaitu `{judul game: [("2026-11-30", 61.2), ...]}` dengan tanggal ISO awal minggu.
- **Yang tertahan:** grafik di halaman Tren.
- **Langkah:** jalankan penarik Wikipedia Pageviews + Google Trends Indonesia,
  simpan di `data/real/`, ekspos deret mingguan.

---

## Okta — PM & QA

### 7. Katalog tambahan → `catalog` (opsional)
- **File/modul:** `docs/catalog.md` (atau sumber lain yang dibaca adapter)
- **Adapter:** `core.adapters.GameCatalog -> build_overrides()['catalog']`
- **Bentuk data:** `games() -> list[GameCard]`: `game_id`, `title`,
  `mechanic` (salah satu dari 5 mekanik engine), `description`, `rules`,
  `tags` jenis acara (`kajian`, `kelas`, `sosialisasi`, `arisan`).
- **Catatan:** library 5 game sudah dibaca dari `data_engineering/catalog/games_catalog.json`; adapter ini hanya bila PM menambah katalog sendiri.

### 8. Dokumen ground truth mingguan
- **File:** `docs/GROUND_TRUTH.md`
- **Adapter:** tidak dipanggil app.
- **Isi:** catatan mingguan apakah ranking library STABIL atau BERUBAH.

---

## Keputusan PM yang masih ditunggu

1. **Nama dua mekanik tambahan.** Project Plan menyebut "5 mekanik" dan hanya
   menamai kuis, survival, dan kubu. App Developer mengusulkan `sabotage`
   (penyusup) dan `speed` (ronde cepat). Keduanya ditandai
   "belum dikonfirmasi PM" di UI dan **tidak** dijadikan pilihan default.
2. **Aturan skor tiap mekanik** (sekarang: benar 100; survival bertahan 100;
   penyusup 150 bila mayoritas salah; speed 50 + bonus kecepatan maksimal 50 +
   25 untuk penjawab benar pertama).
3. **Pemenang mekanik kubu**: total kubu atau rata-rata per anggota?
4. **Lama penyimpanan room setelah selesai** (sekarang 10 menit, lalu dihapus).

## Yang sudah jalan tanpa bagian lain (bagian Rhama)

- Mekanik khusus 4 game library (17 Des): `tabu` (Tabu Kilat), `frekuensi` (Satu
  Frekuensi), `undercover` (Undercover), `gelombang` (Gelombang Pikiran), di
  `engine/mechanics/`. Semua tetap memakai alur ronde pilihan ganda, ditambah peran
  rahasia per ronde (`Room.notes`, `RoomView.spectators`, `Question.secret`). Bank
  konten bawaan 15 item per game di `engine/content/` (tombol "Isi dari bank konten"
  di Buat Manual). Kelima game library sekarang bisa dibuka sebagai room.
- Engine room 5 mekanik: `quiz`, `survival`, `kubu` (sesuai dokumen) +
  `sabotage`, `speed` (ditandai belum dikonfirmasi PM).
- State machine `lobby → brief → question → answer → reveal → score → final`
  dengan deadline epoch absolut dan transisi compare-and-set.
- `RoomStore`: maksimal 20 room aktif, room idle > 2 jam dihapus.
- Batas sistem terpusat di [core/config.py](core/config.py).
- Halaman host dan peserta untuk HP, QR, timer, papan skor.
- Buka room lewat halaman Buat Manual dengan soal tulisan host.
- Persiapan deploy: `requirements.txt`, `.streamlit/`, README.

