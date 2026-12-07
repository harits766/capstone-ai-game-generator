# 🛠️ Data Engineering

Lapisan data buat AI Game Generator: katalog game, dataset (sintetis), ETL, tabel fitur siap-ML, dan cek kualitas.

> ⚠️ Dataset di sini **sintetis/simulasi** (belum ada log pemakaian nyata). Detail cara bangkitinnya ada di [DATA_DICTIONARY.md](DATA_DICTIONARY.md#asumsi-simulasi).

## Isi folder

```
data_engineering/
├── catalog/
│   ├── games_catalog.json      ← sumber kebenaran: 35 game + atribut desainnya
│   ├── GAME_CATALOG.md         ← versi enak dibaca (generated)
│   └── trend_keywords.json     ← keyword tren per mekanik
├── data/
│   ├── raw/                    ← data mentah (sengaja kotor)
│   ├── clean/                  ← hasil ETL: games, events, plays, feedback, trends_weekly
│   └── features/               ← game_features.csv, play_features.csv, feature_spec.json
├── reports/etl_report.json     ← berapa baris dibuang/dibenerin tiap run
├── scripts/
│   ├── generate_synthetic.py
│   ├── etl_clean.py
│   ├── build_features.py
│   ├── validate.py
│   └── render_catalog_md.py
├── run_pipeline.py
├── DATA_DICTIONARY.md
└── requirements.txt            ← cuma pandas + numpy
```

## Jalanin

```bash
pip install -r data_engineering/requirements.txt
python data_engineering/run_pipeline.py          # generate → ETL → features → validate
```

Hasilnya deterministik (seed 42), jadi CSV yang ke-commit = hasil run ini. `--seed 7` buat bikin versi dataset lain (misal buat uji robust).

## Angka singkat (seed 42)

| Tabel | Baris |
|---|---|
| games | 35 |
| events | 420 acara |
| plays | ±1.900 sesi |
| feedback | ±12.700 rating |
| trends_weekly | 23 keyword × 48 minggu |

---

## 🤝 Hand-off ke ML Engineer

Mulai dari `data/features/`. Ga perlu nyentuh raw/clean kecuali mau fitur baru.

### 1. Skor library (Top-10)
`game_features.csv` (35 baris). Target `engagement_score` (0–1) = gabungan rating (Bayesian), mau main lagi, selesai, minta ulang, dan porsi pemain aktif. Bobotnya di `feature_spec.json`.

- Baseline paling simpel: urutkan `engagement_score`, ambil 10 teratas.
- Kalau mau model: pakai atribut katalog (kolom `numeric`/`categorical` bagian atribut) buat **prediksi** `engagement_score`, berguna buat game baru yang belum punya data main (cold start, misalnya hasil chain desainer game dari GenAI).
- ⚠️ Jangan masukin komponen target (rating_bayes, completion_rate, dst) sebagai fitur pas prediksi `engagement_score`, itu bocor.

### 2. Rekomendasi per konteks acara
`play_features.csv` (1 baris per sesi). Fitur & target udah dipisah di `feature_spec.json`:
- fitur: konteks acara (event_type, venue, n_participants, slot_order, jam) + atribut game + `trend_interest_prev_week`
- target: `avg_rating` (regresi), `completed` / `replay_requested` (klasifikasi), `would_play_again_rate`, `active_ratio`
- split waktu udah ada di kolom `split` (train < Sep, valid Sep–Okt, test Nov). Jangan diacak, biar evaluasinya jujur.
- kolom di `post_play_do_not_use_as_feature` cuma ketahuan setelah game dimainin, jangan dipakai buat fitur.

Pola pakainya: buat acara baru, isi konteksnya, skor semua game di katalog, urutkan → Top-N buat acara itu.

### 3. Slot eksperimental
Fitur tren di `game_features.csv`: `trend_momentum` (>1 = lagi naik), `trend_slope_12w`, `trend_level_last4w`. Cocok buat milih 1 game "lagi naik" di luar Top-10, atau buat bobot eksplorasi.

### 4. Kalau butuh fitur tambahan
Bilang aja, tambahinnya di `build_features.py` biar semua orang dapet versi yang sama. Abis ubah, jalanin `run_pipeline.py` dan pastiin `validate.py` 26/26 lolos.

## Ganti ke data nyata nanti

- **Tren**: output pipeline tren nyata tinggal disimpan dengan kolom `week_start, keyword, region, interest` ke `data/raw/trends_weekly_raw.csv`, keyword-nya didaftarin di `catalog/trend_keywords.json`.
- **Log aplikasi**: kalau app udah nyimpen sesi main & rating, ekspor ke format `play_logs_raw.csv` / `feedback_raw.csv` (kolomnya di DATA_DICTIONARY), terus skip langkah generate.
- **Game baru**: tambah entri di `games_catalog.json` dengan atribut lengkap, jalanin ulang pipeline.
