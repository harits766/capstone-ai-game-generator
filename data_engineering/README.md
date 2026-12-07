# 🛠️ Data Engineering

Lapisan data buat AI Game Generator: katalog game, dataset (sintetis), ETL, tabel fitur siap-ML, dan cek kualitas.

> ⚠️ Dataset di sini **sintetis/simulasi** (belum ada log pemakaian nyata). Kenapa sintetis, gimana cara bangkitinnya, batasannya, dan jalur ganti ke data asli ada di **[SYNTHESIS.md](SYNTHESIS.md)**.

**Batas peran:** Data Engineer *nyediain data* (katalog, dataset, ETL, tabel fitur, cek kualitas, dokumentasi). Folder ini **ga berisi model ML**. Bikin, latih, dan evaluasi model = tugas ML Engineer di branch `ml-engineer`.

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
├── DATA_DICTIONARY.md         ← arti tiap kolom
├── SYNTHESIS.md               ← kenapa sintetis, cara bikin, batasan, jalur data asli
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

### Yang lu terima
| File | Isi | Pakai buat |
|---|---|---|
| `data/features/game_features.csv` | 35 baris, 1 per game: atribut katalog + agregat perilaku + fitur tren + target `engagement_score` | skor library Top-10, cold start game baru |
| `data/features/play_features.csv` | ±1.900 baris, 1 per sesi: konteks acara + atribut game + tren minggu sebelumnya + target per sesi + kolom `split` | rekomendasi per konteks acara |
| `data/features/feature_spec.json` | daftar kolom per peran: `id`, `categorical`, `numeric`, `target`, kolom jangan-dipakai, aturan split, `schema_version` | langsung jadi daftar `X` / `y` |
| `data/clean/*.csv` | tabel bersih (games, events, plays, feedback, trends) | kalau butuh fitur baru |

### Janji dari sisi data (kontrak)
- **Skema stabil.** Nama & tipe kolom di `feature_spec.json` ga berubah tanpa naik `schema_version` + kabar di grup.
- **Split waktu tetap**: train < 1 Sep 2026 ≤ valid < 1 Nov 2026 ≤ test. Jangan diacak.
- **Fitur numerik ga ada NaN** (dicek `validate.py`). Target `avg_rating` bisa NaN kalau sesi itu ga ada yang ngisi feedback, filter dulu.
- **Anti-leakage**: tren diambil dari minggu *sebelum* acara; kolom yang baru ketahuan setelah main ada di `post_play_do_not_use_as_feature`.
- **Regenerate kapan aja**: `python data_engineering/run_pipeline.py` (hasil sama persis), atau `--seed N` buat replika lain.

### Yang ML lakuin selanjutnya
1. **Load** `play_features.csv`, ambil kolom dari `feature_spec.json`, one-hot kolom `categorical`.
2. **Baseline**: rata-rata `avg_rating` per game dari split train → urutkan. Ini pembanding minimal.
3. **Model rekomendasi per konteks**: latih model (regresi `avg_rating` / klasifikasi `completed` atau `replay_requested`) di train, tuning di valid, lapor di test. Bandingin sama baseline.
4. **Library Top-10**: buat tiap tipe acara, skor semua game di katalog pakai model → ambil 10 teratas. Bandingin juga sama urutan `engagement_score` di `game_features.csv`.
5. **Slot eksperimental**: dari game di luar Top-10, pilih yang `trend_momentum` paling tinggi (atau aturan eksplorasi lain).
6. **Cold start**: model `engagement_score` dari atribut katalog aja (tanpa kolom perilaku) buat game baru dari GenAI.
7. **Uji robust**: ulangi evaluasi di dataset `--seed` lain; hasil yang konsisten = pipeline sehat.
8. **Laporan**: sebut jelas datanya sintetis + batasan dari SYNTHESIS.md bagian 3.

### Butuh fitur / kolom tambahan?
Minta ke Data Engineer. Ditambahin di `build_features.py` biar semua orang pakai versi yang sama, terus `run_pipeline.py` harus tetap 26/26 lolos.

## Ganti ke data nyata nanti

Detail sumber, mapping, dan kenapa belum bisa dipakai sekarang ada di [SYNTHESIS.md bagian 4](SYNTHESIS.md#4-jalur-ke-data-asli). Ringkasnya:


- **Tren**: output pipeline tren nyata tinggal disimpan dengan kolom `week_start, keyword, region, interest` ke `data/raw/trends_weekly_raw.csv`, keyword-nya didaftarin di `catalog/trend_keywords.json`.
- **Log aplikasi**: kalau app udah nyimpen sesi main & rating, ekspor ke format `play_logs_raw.csv` / `feedback_raw.csv` (kolomnya di DATA_DICTIONARY), terus skip langkah generate.
- **Game baru**: tambah entri di `games_catalog.json` dengan atribut lengkap, jalanin ulang pipeline.
