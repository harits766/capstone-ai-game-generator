# models/ — bagian ML Engineer

Model yang mengubah data Data Engineer (`data_engineering/data/features/`) jadi
ranking library 5 game untuk App Developer.

```
trend_panel.csv ─► trend.py  (5 model + 2 baseline, 2 sinyal) ─┐
bgg_appeal.csv  ─► appeal.py (daya tarik / cold start, BGG)  ──┼─► scoring.py ─► library_scores.csv
game_profiles.csv ────────────────────────────────────────────┘        │
                                                                        ▼
                         ranker.py: LibraryRanker.top_games(profile) + model_report()
                                     └─ disambung di integrations.py → build_overrides()['ranker']
```

## Latih ulang

```bash
pip install -r requirements.txt
python -m models.train      # ±20 detik, menulis models/artifacts/
pytest -q tests/test_models.py
```

Jalankan lagi tiap data tren di-refresh (Senin). App tidak melatih apa pun saat
jalan: cuma membaca `models/artifacts/`.

## 1. Model tren (`trend.py`)

- **Data:** 10 seri (5 game library + 5 game pembanding) × 105 minggu, Wikipedia
  Pageviews (log) dan Google Trends ID.
- **Target:** nilai minggu depan. Model belajar selisih terhadap minggu ini.
- **Split waktu dari Data Engineer:** train < 4 Mei 2026 ≤ valid < 31 Agu 2026 ≤ test.
- **Pembanding:** baseline naif (minggu depan = minggu ini), baseline rata-rata
  4 minggu, Ridge, Huber, Random Forest, HistGradientBoosting, MLP.
- **Aturan pilih (di valid saja, test tidak dipakai untuk memilih):** model wajib mengalahkan
  baseline naif di MAE valid; dari yang lolos, MAE valid terkecil di antara model dengan
  akurasi arah ≥ 50% (lebih baik dari lempar koin). Kalau tidak ada model yang mengalahkan
  naif, pakai baseline naif.
- **Metrik test:** MAE, akurasi arah (naik/turun), ROC-AUC arah, **Precision@3**
  (dari 3 seri yang diprediksi paling naik tiap minggu, berapa yang benar naik).
  Precision@10 di Project Plan tidak bermakna untuk library 5 game.

## 2. Model daya tarik (`appeal.py`)

Cold start: game kita dan game custom belum punya riwayat minat. Model belajar
dari ±4.300 game party BoardGameGeek: dari profil (pemain, durasi, umur,
kategori, mekanik) tebak apakah game "disukai" (rating rata-rata ≥ median data
latih). Holdout 20% + 5-fold CV, metrik ROC-AUC. Game custom diskor lewat profil
game library terdekat dengan pemain & durasi ditimpa.

## 3. Skor library (`scoring.py`, `ranker.py`)

```
skor_dasar = 0,65 × tren + 0,35 × daya_tarik
tren       = 0,40 momentum Wikipedia + 0,30 momentum Google Trends + 0,30 level Wikipedia
skor_akhir = 0,6 × skor_dasar + 0,4 × kecocokan_acara   (bila profil acara diberikan)
kecocokan  = rata-rata(pemain, durasi, jenis acara); pemain di luar batas → skor × 0,5
```

`GameCard.trend_delta` = perkiraan perubahan kunjungan Wikipedia minggu depan
(0,07 = naik 7%). Tag `bisa-dimainkan` / `belum-ada-mekanik-engine` mengikuti
`engine.library.PLAYABLE_MECHANIC` milik App Developer.

## Batasan

- Sinyal Google Trends banyak bernilai 0 (volume di bawah ambang Google), jadi
  untuk sinyal ini baseline naif yang terpilih. Model tren efektif dari Wikipedia.
- Wikipedia & BGG = minat global, bukan khusus Indonesia (lihat DATA_DICTIONARY).
- Bobot skor adalah keputusan desain, bukan hasil latih; dicatat di `model_report.json`.

## Retrain dari feedback pengguna

- Sumber: `feedback.csv` di branch `data` (form akhir game di HP peserta + layar host).
- Workflow mingguan mengambil file itu sebelum `python -m models.train`. Admin juga punya tombol
  **Retrain sekarang** di halaman Feedback & Alert.
- `models/feedback.py::train` melatih **model feedback** → `artifacts/feedback_model.json`:
  - kepuasan per game = rata-rata (tepat−1)/4, (seru−1)/4, % mau main lagi;
  - di-shrink ke rata-rata semua game (empirical Bayes, prior setara 10 feedback), jadi
    2-3 rating ekstrem tidak bisa melempar ranking;
  - game dipakai kalau feedback-nya ≥ 5, model aktif kalau total ≥ 10;
  - korelasi Spearman skor model vs kepuasan dicatat (ranking ML sejalan dengan pengguna?).
- Ranking: `skor = (1 − w) × skor model + w × kepuasan`, `w = 20% × n / (n + 20)`. Feedback live
  dipakai kalau terbaca; kalau tidak, pakai model feedback hasil retrain.
