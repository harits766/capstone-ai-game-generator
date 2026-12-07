# Data Dictionary

> ⚠️ **Semua data di folder ini sintetis (simulasi).** Aplikasi belum punya log pemakaian nyata, jadi data acara, sesi main, feedback, dan tren dibangkitkan oleh `scripts/generate_synthetic.py` dengan seed tetap (default 42). Perilaku pemain diturunkan dari atribut desain tiap game di katalog + noise acak (ringkasan di [Asumsi simulasi](#asumsi-simulasi), detail lengkap di [SYNTHESIS.md](SYNTHESIS.md)). Skema tabel tren sama dengan output pipeline tren nyata, jadi nanti tinggal diganti.

Periode data: 5 Jan – 29 Nov 2026 (48 minggu). Region: Indonesia.

## Alur data

```
catalog/games_catalog.json ─┐
catalog/trend_keywords.json ┤
                            ▼
          generate_synthetic.py ──► data/raw/*.csv   (kotor: duplikat, format campur, outlier)
                            ▼
                 etl_clean.py   ──► data/clean/*.csv (+ reports/etl_report.json)
                            ▼
              build_features.py ──► data/features/*.csv + feature_spec.json
                            ▼
                    validate.py ──► 26 cek kualitas (exit 1 kalau gagal)
```

---

## 1. `catalog/games_catalog.json` → `data/clean/games.csv`

Satu baris per game (35 game). Di CSV, kolom list digabung pakai `|`.

| Kolom | Tipe | Keterangan |
|---|---|---|
| game_id | str | ID unik (slug) |
| name | str | Nama tampilan |
| category | str | `kompetisi_kubu`, `aksi_heboh`, `eliminasi`, `reflektif`, `klasik_*` |
| mechanic_primary | str | Mekanik utama (trivia, word, bluff, voting, social_deduction, physical, deep_talk, ...) — kunci join ke tren |
| mechanics | list | Semua mekanik/tag |
| description, how_to_play | str / list | Penjelasan & langkah main |
| players_min, players_max | int | Batas jumlah pemain |
| players_ideal_min, players_ideal_max | int | Rentang jumlah pemain paling pas |
| duration_min | int | Durasi khas satu sesi (menit) |
| setup_min | int | Waktu persiapan (menit) |
| props / n_props | list / int | Properti fisik yang dibutuhkan |
| needs_phone | bool | Pemain main lewat HP masing-masing |
| realtime_scoring | bool | Skor/hasil langsung tampil ke semua pemain |
| team_based | bool | Ada kubu/tim |
| participation_expected | float 0–1 | Perkiraan porsi pemain yang aktif ikut (bukan cuma nonton) dalam satu sesi, dari aturan mainnya |
| physical_intensity | 0/1/2 | 0 = duduk, 1 = sedikit gerak, 2 = lari/fisik |
| conversation_depth | 0/1/2 | 0 = ringan, 2 = cerita/diskusi mendalam |
| content_source | str | Asal konten: bank soal, host, pemain, AI |
| customizable_from_material | bool | Konten bisa dibikin dari materi acara (dokumen host) |
| ai_assisted | bool | Ada bagian yang dibantu LLM |
| indoor_ok, outdoor_ok | bool | Bisa dimainkan di dalam / luar ruangan |
| default_timers_s | json | Timer default per fase (detik), kalau ada |

## 2. `data/clean/events.csv`

| Kolom | Tipe | Keterangan |
|---|---|---|
| event_id | str | `EV0001`… urut tanggal |
| event_date | datetime | Mulai acara |
| event_week | date | Senin minggu acara |
| event_type | str | `kajian_halaqah`, `organisasi_kampus`, `kelas_kampus`, `reuni_alumni`, `acara_kantor`, `arisan_keluarga` |
| n_participants | int | Jumlah peserta terdaftar |
| venue | str | `indoor`, `outdoor`, `mixed` |
| planned_duration_min | int | Durasi acara yang direncanakan |
| host_device | str | Perangkat host |
| city | str | Kota |

## 3. `data/clean/plays.csv` — satu sesi main satu game

| Kolom | Tipe | Keterangan |
|---|---|---|
| play_id | str | ID sesi |
| event_id, game_id | str | FK ke events & games |
| slot_order | int | Urutan game di acara itu (1 = pertama) |
| started_at | datetime | Mulai sesi (sudah diseragamkan dari ISO / dd/mm/yyyy / epoch) |
| setup_seconds | float | Waktu persiapan |
| duration_seconds | float | Durasi main; **NaN** kalau outlier (≤0 atau > 3× durasi khas) |
| duration_outlier | bool | Penanda durasi yang di-NaN-kan |
| n_players | int | Pemain yang hadir di sesi |
| n_active_players | int | Pemain yang benar-benar input/ikut (di-cap ≤ n_players) |
| active_ratio | float | n_active_players / n_players |
| rounds_played | int | Jumlah ronde |
| completed | bool | Sesi selesai sampai akhir |
| replay_requested | bool | Host/pemain minta main lagi |
| skipped_by_host | bool | Dihentikan host sebelum selesai |

## 4. `data/clean/feedback.csv` — rating dari pemain setelah sesi

| Kolom | Tipe | Keterangan |
|---|---|---|
| feedback_id | str | ID |
| play_id | str | FK ke plays |
| player_id | str | ID pemain anonim (`U00001`…) |
| submitted_at | datetime | Waktu kirim |
| rating | Int 1–5 | Rating keseluruhan; NaN kalau kosong/di luar skala |
| fun_score | Int 1–5 | "Seberapa seru"; NaN kalau kosong |
| would_play_again | bool | Mau main lagi? |
| comment | str | Komentar singkat (boleh kosong) |
| device | str | android / ios / laptop |

## 5. `data/clean/trends_weekly.csv`

Indeks minat pencarian mingguan (0–100, dinormalisasi per keyword, 100 = puncak keyword itu).

| Kolom | Tipe | Keterangan |
|---|---|---|
| week_start | date | Senin |
| keyword | str | Kata kunci (lihat `catalog/trend_keywords.json`) |
| region | str | `ID` |
| interest | float | 0–100, minggu kosong diisi interpolasi linear |
| interest_imputed | bool | True kalau hasil interpolasi |
| mechanic | str | Mekanik yang diwakili keyword (1 keyword bisa >1 baris) |

## 6. `data/features/game_features.csv` — 1 baris per game

Atribut katalog (numerik + bool + kategori) ditambah:

| Kolom | Keterangan |
|---|---|
| n_plays, n_events | Berapa kali dimainkan / di berapa acara |
| completion_rate, replay_rate, skip_rate | Rata-rata flag dari plays |
| avg_active_ratio | Rata-rata porsi pemain aktif |
| median_duration_min, avg_setup_min, avg_players | Agregat sesi |
| n_ratings, rating_mean, rating_std, pct_rating_4plus, fun_mean | Agregat feedback |
| would_play_again_rate, comment_rate | Agregat feedback |
| rating_bayes | Rating rata-rata dengan shrinkage ke rata-rata global (prior m = 30), biar game yang jarang dimainkan ga kebesaran/kekecilan |
| trend_level_last4w | Rata-rata minat 4 minggu terakhir untuk `mechanic_primary` |
| trend_momentum | last4w / 8 minggu sebelumnya (>1 = lagi naik) |
| trend_slope_12w, trend_slope_all | Kemiringan garis tren 12 minggu terakhir / seluruh periode |
| **engagement_score** | **Target.** 0.35·rating_bayes + 0.20·would_play_again_rate + 0.15·completion_rate + 0.15·replay_rate + 0.15·avg_active_ratio, masing-masing di-min-max antar game (0–1) |

## 7. `data/features/play_features.csv` — 1 baris per sesi

Gabungan plays + events + atribut game + agregat feedback per sesi, plus:

| Kolom | Keterangan |
|---|---|
| month, weekday, hour | Dari event_date |
| size_in_ideal / size_in_range | n_players masuk rentang ideal / batas game |
| venue_fit | Venue acara cocok sama indoor_ok/outdoor_ok game |
| trend_interest_prev_week | Minat mekanik game di **minggu sebelum** acara (anti-leakage) |
| avg_rating, avg_fun, would_play_again_rate, n_feedback | Agregat feedback sesi itu |
| split | `train` (< 1 Sep 2026), `valid` (Sep–Okt), `test` (≥ 1 Nov 2026) |

Peran tiap kolom (fitur / target / jangan-dipakai) ada di `data/features/feature_spec.json`.

---

## Asumsi simulasi

Generator memakai satu nilai "keseruan laten" per sesi:

```
u = Σ bobot × atribut game   (participation_expected, realtime_scoring, team_based, setup, properti, durasi, ...)
  + kecocokan konteks         (jumlah pemain vs rentang ideal, venue vs fisik, jenis acara vs kedalaman obrolan, urutan slot)
  + efek acak per game ~ N(0, 0.12)
  + noise per sesi     ~ N(0, 0.35)
```

Dari `u` diturunkan: peluang selesai, peluang minta main lagi, porsi pemain aktif, dan rating tiap responden (+ noise per orang). Bobot lengkapnya ada di `SIM_WEIGHTS` di `scripts/generate_synthetic.py`. Tren dibangkitkan per keyword dari level dasar + kemiringan + musiman + lonjakan musim kumpul (Ramadan/Lebaran) + noise.

Karena sintetis, hasil analisis di atas data ini mencerminkan asumsi simulasi tersebut, bukan perilaku pengguna sungguhan. Begitu ada log nyata dari aplikasi, pipeline yang sama (ETL → features → validate) bisa dipakai dengan mengganti `data/raw/`.

## Kualitas data mentah (yang dibereskan ETL)

Ringkasan angka tiap run ada di `reports/etl_report.json`:
- nama game ditulis beda-beda (huruf besar/kecil, spasi, strip) → dipetakan ke `game_id`
- 3 format timestamp (ISO, `dd/mm/yyyy HH:MM`, epoch detik)
- boolean campur (`true/1/True`, `ya/tidak`)
- baris duplikat (double submit) di plays & feedback
- feedback yatim (play_id ga ada)
- rating kosong / di luar 1–5
- durasi negatif / nol / kelamaan
- n_active_players > n_players (reconnect dihitung dua kali)
- minggu tren yang kosong
