# Kenapa Sintetis & Gimana Cara Bikinnya

Dokumen ini jelasin tiga hal: **kenapa** dataset utama dibikin sintetis, **gimana persisnya** data itu dibangkitkan, dan **jalur ke data asli** (apa yang bisa gantiin / validasi, dan kenapa belum bisa jadi sumber utama sekarang).

---

## 1. Kenapa sintetis

Yang dibutuhin model rekomendasi adalah **log sesi main**: game apa dimainin di acara apa, berapa orang, berapa yang aktif ikut, selesai atau nggak, ratingnya berapa. Data kayak gini belum ada:

| Alasan | Penjelasan |
|---|---|
| **Ga ada dataset publik yang cocok** | Dataset game yang ada (BoardGameGeek, Steam, Kaggle) isinya rating *board game / video game* dari reviewer online. Bukan sesi party game di acara kumpul kecil (10–50 orang) di Indonesia, dan ga ada konteks acaranya (kajian, arisan, kantor, dst). |
| **Aplikasi belum dipakai luas** | Log aplikasi baru ada kalau app udah dipakai banyak acara. Sampai deadline (18 Des 2026) paling cuma ada segelintir acara uji coba, ga cukup buat train/valid/test. |
| **Data uji coba yang ada terlalu kecil & beda granularitas** | Form evaluasi dari acara uji coba: 1 acara, belasan responden, rating per *mode* (bukan per game), skala 1–4. Cukup buat cek arah, ga cukup buat dataset utama. |
| **Privasi** | Data acara asli isinya nama peserta, cerita pribadi (game deep talk), dan jawaban rahasia. Ga etis dan ribet izin kalau dijadiin dataset yang di-commit ke repo publik/tim. |
| **Waktu** | Capstone ±3 minggu. Ngumpulin ratusan sesi nyata ga mungkin; tim ML tetep butuh data dengan skema final dari minggu pertama biar bisa kerja paralel. |

Jadi dataset sintetis dipakai buat: (a) **ngunci skema & pipeline** (raw → clean → features) dari sekarang, (b) ngasih ML engineer data yang cukup besar buat bangun & uji alur modelnya, (c) nanti tinggal ganti sumber `data/raw/` ke data asli tanpa ubah kode hilir.

---

## 2. Cara bangkitinnya (detail)

Semua di `scripts/generate_synthetic.py`, seed default **42** (`--seed` buat ganti). Urutannya:

### 2.1 Katalog → atribut desain
`catalog/games_catalog.json` berisi 35 game dengan atribut yang **diisi dari aturan main tiap game**, bukan dari data: jumlah pemain (batas & ideal), durasi, waktu setup, properti, pakai HP atau nggak, skor realtime, berbasis kubu, `participation_expected` (porsi pemain yang aktif ikut menurut aturan; misal game hot-seat ±0.3, game yang semua jawab di HP 1.0), intensitas fisik, kedalaman obrolan, indoor/outdoor.

### 2.2 Acara (`events_raw.csv`, 420 baris)
| Kolom | Distribusi |
|---|---|
| event_type | kategorikal, bobot: kajian 22%, organisasi kampus 20%, kantor 16%, kelas 14%, reuni 14%, arisan 14% |
| n_participants | lognormal, median per tipe (arisan 14 … kelas 30), σ = 0.35, di-clip 5–70 |
| venue | outdoor dengan peluang per tipe (10–35%), sisanya 15% mixed, lainnya indoor |
| tanggal | uniform 48 minggu (5 Jan – 29 Nov 2026), jam dari slot acara umum |

### 2.3 Sesi main (`play_logs_raw.csv`)
Tiap acara milih 3–6 game tanpa pengembalian. Game yang batas pemainnya ga cocok sama jumlah peserta bobotnya 0.25 (host jarang milih yang ga muat). Tiap sesi dihitung **keseruan laten `u`**:

```
u = Σ SIM_WEIGHTS × atribut game + kecocokan konteks + efek_game ~ N(0, 0.12) + noise_sesi ~ N(0, 0.35)
```

| Bobot (`SIM_WEIGHTS`) | Nilai | Asumsi di baliknya |
|---|---|---|
| participation_expected | +1.20 | Di acara kumpul, keluhan paling umum "cuma beberapa orang yang main, sisanya nonton". Makin banyak yang ikut aktif, makin seru. |
| realtime_scoring | +0.45 | Feedback instan (skor, leaderboard) bikin orang tetap terlibat. |
| team_based | +0.30 | Rivalitas kubu nambah semangat. |
| customizable_from_material | +0.20 | Konten yang nyambung sama acara lebih relevan. |
| setup_min | −0.025 / menit | Persiapan lama bikin momentum turun. |
| needs_props | −0.20 | Butuh properti = ribet, sering kurang. |
| duration_over_15 | −0.012 / menit | Game kelamaan bikin bosen. |
| size_outside_ideal / range | −0.35 / −1.00 | Kebanyakan atau kekurangan orang bikin game ga jalan. |
| outdoor_physical | +0.40 | Game fisik lebih asik di luar. |
| indoor_needs_outdoor | −0.80 | Game lapangan dipaksa di dalam ruangan. |
| reflective_event_depth2 | +0.65 | Kajian/arisan/reuni cocok buat deep talk. |
| office_event_depth2 | −0.20 | Acara kantor kurang cocok buat curhat. |
| late_slot_long_game | −0.08 / slot | Game panjang di akhir acara, orang udah capek. |

Dari `u` diturunkan:
- `completed` ~ Bernoulli(sigmoid(2.0 + 0.9·(u − 1.4)))
- `replay_requested` ~ Bernoulli(sigmoid(−1.2 + 1.1·(u − 1.4))), cuma kalau selesai
- `active_ratio` = participation_expected × U(0.82, 1.0) + 0.05·tanh(u − 1.5)
- `duration_seconds` = durasi khas × U(0.85, 1.25) kalau selesai, × U(0.25, 0.7) kalau berhenti di tengah
- `n_players` = peserta × U(0.75, 1.0) (ga semua ikut tiap game)

### 2.4 Feedback (`feedback_raw.csv`)
35–85% pemain aktif ngisi. Tiap responden: `lat = u + N(0, 0.80)`, lalu
- `rating` = round(3.45 + 0.55·(lat − 1.4)), di-clip 1–5
- `fun_score` = rating + N(0, 0.6), di-clip 1–5
- `would_play_again` ~ Bernoulli(sigmoid(−0.1 + 0.9·(lat − 1.4)))
- `comment`: 55% ngisi, dipilih dari kumpulan komentar positif/netral/negatif sesuai rating

### 2.5 Tren (`trends_weekly_raw.csv`)
Per keyword (`catalog/trend_keywords.json`): `interest = base + slope·minggu + 6·sin(musiman 26 minggu) + 8 (minggu 9–12, musim Ramadan/Lebaran) + N(0, 4)`, lalu dinormalisasi 0–100 per keyword (kayak Google Trends). `base` & `slope` per keyword ada di file itu.

### 2.6 Data kotor yang sengaja disuntik
Biar ETL bener-bener diuji kayak data lapangan: nama game ditulis beda-beda (±35%), 3 format timestamp, bool campur (`true/1/ya`), durasi ngaco (±1.2%), n_active > n_players (±1%), rating kosong (3%) / di luar skala (1%), duplikat plays (1%) & feedback (2%), 25 feedback yatim, 2% minggu tren kosong. Angka pembersihannya tiap run ada di `reports/etl_report.json`.

### 2.7 Reproducible
`python data_engineering/run_pipeline.py` → hasil identik sama yang di-commit. `--seed N` buat bikin replika lain (berguna buat ML ngecek model stabil di beberapa dataset).

---

## 3. Batasan (wajib disebut di laporan)

- **Pola di data = asumsi simulasi.** Model yang dilatih di sini belajar ulang `SIM_WEIGHTS`, bukan perilaku manusia nyata. Ranking game yang keluar adalah konsekuensi asumsi "game yang ngajak semua orang aktif lebih seru", bukan temuan empiris.
- Atribut katalog (terutama `participation_expected`) diisi manual dari aturan main, ada subjektivitas.
- Ga ada efek individu pemain (selera, kenal/nggaknya antar pemain), efek host, atau efek urutan yang kompleks.
- Tren sintetis ga mencerminkan Google Trends asli.
- Evaluasi model di data ini cuma buktiin **pipeline-nya jalan**, bukan akurasi di dunia nyata.

---

## 4. Jalur ke data asli

Skema raw sengaja disamain sama yang bakal dihasilin sumber asli, jadi yang diganti cuma isi `data/raw/`.

| Sumber asli | Ngisi tabel apa | Cara mapping | Status / kenapa belum jadi sumber utama |
|---|---|---|---|
| **Log aplikasi** (tiap room nyimpen game yang dimainin, jumlah pemain, yang input, selesai/nggak) | `play_logs_raw` | Ekspor per sesi → kolom sama persis | Paling ideal. Belum ada karena app belum dipakai banyak acara. |
| **Form rating 1-klik di akhir tiap game** (di app) | `feedback_raw` | 1 respon = 1 baris; skala 1–5 | Perlu ditambah di app (tugas App Developer), lalu kumpulin. |
| **Form evaluasi acara uji coba** (Google Form) | validasi saja | Rating 1–4 → 1–5 (linear), per *mode* → dipetakan ke game di mode itu | Cuma 1 acara, belasan orang, granularitas per mode. Dipakai buat **cek arah**: apakah mode yang dibilang paling seru juga tinggi di data sintetis. |
| **Google Trends (ID) / Wikipedia Pageviews** | `trends_weekly_raw` | `week_start, keyword, region, interest` (format sama) | Bisa ditarik lewat pipeline mingguan (GitHub Actions). Sandbox dev ga bisa akses, dan keyword party game lokal sering volumenya terlalu kecil (banyak nol). |
| **BoardGameGeek / TidyTuesday board games** | prior atribut katalog | Mekanik BGG → `mechanics`, rating BGG → prior daya tarik per mekanik | Domain beda (board game, reviewer global), cuma cocok buat cold-start / prior, bukan target. |
| **Survei preferensi singkat** (Google Form ke 50–100 orang: "dari 35 game ini, mana yang mau kamu mainin di acara X?") | validasi `SIM_WEIGHTS` | Hitung urutan preferensi per tipe acara, bandingin sama ranking data sintetis (Spearman) | Butuh waktu sebar & kumpul; bisa jadi tambahan kalau sempat sebelum deadline. |

**Langkah ganti ke data asli:**
1. Taruh file asli di `data/raw/` dengan nama & kolom yang sama (lihat DATA_DICTIONARY).
2. Lewatin langkah `generate_synthetic.py` (jalanin `etl_clean.py` → `build_features.py` → `validate.py`).
3. Kalau datanya campuran (asli + sintetis), tambah kolom `source` (`real`/`synthetic`) di raw biar ML bisa bobotin atau evaluasi khusus di data asli.
