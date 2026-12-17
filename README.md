# 🎲 AI Game Generator

**Capstone Project Data Science & Generative AI · Celerates (26 Nov – 18 Des 2026)**

Rekomendasi game party berbasis tren dan pembuat soal otomatis dari materi acara. Host cerita soal acaranya + upload materi, sistem milih game yang lagi naik daun (data tren nyata), bikin soal dari materi, terus buka room yang dimainin bareng di HP.

> Detail lengkap (tujuan, jadwal, job desk) ada di Project Plan (Google Doc tim).

## 👥 Branch per peran

Repo ini sengaja masih kosong. Tiap peran punya branch sendiri dan bebas nentuin struktur + gaya ngerjainnya.

| Peran | Branch | Garis besar tugas |
|---|---|---|
| Data Engineer | `data-engineer` | data tren (Wikipedia Pageviews + Google Trends ID), dataset BGG, refresh mingguan, EDA |
| ML Engineer | `ml-engineer` | model tren (5 model + 2 baseline), model daya tarik, skor library, evaluasi |
| GenAI Engineer | `genai-engineer` | agent Game Master + tools, chain pembuat soal, chain desainer game, pengaman API key |
| App Developer | `app-developer` | Streamlit, engine room 5 game library versi solo + 3 mekanik umum, tampilan HP host & peserta, deploy |
| PM & QA | `pm-qa` | aturan kunci, katalog & library 5 game + 1 custom, test, ground truth mingguan, laporan |

`main` = hasil gabungan yang udah di-review. Kerjaan masuk ke `main` lewat Pull Request dari branch peran.

## 🚀 Mulai

```bash
git clone https://github.com/harits766/capstone-ai-game-generator.git
cd capstone-ai-game-generator
git checkout genai-engineer     # ganti sesuai peran lu
```

## 🌿 Cara kerja bareng (ringkas)

1. `git checkout <branch-peran>` lalu `git pull`
2. `git merge origin/main` biar dapet kerjaan tim lain
3. Ngoding, `git add` + `git commit -m "..."`, `git push`
4. Bagian udah jalan? Buka Pull Request `branch-peran → main`, minta 1 teman review
5. Approve → **Create a merge commit**, branch jangan dihapus

Panduan lengkap (login, PR, sinkron, beresin conflict) ada di **[CONTRIBUTING.md](CONTRIBUTING.md)**.

## ☁️ Deploy (Streamlit Community Cloud)

| App | Main file | Secrets | Isi |
|---|---|---|---|
| Host & peserta | `app.py` | `OPENAI_API_KEY` dan/atau `GEMINI_API_KEY`, `APP_BASE_URL` | Chat Game Master, Buat Manual, Game Custom, room di HP |
| Admin | `admin_app.py` | `ADMIN_PASSWORD`, `GITHUB_TOKEN` (+ key LLM kalau mau status LLM tampil) | Feedback & Alert, Status sistem, Tren, Ground Truth, Model |

Contoh lengkap ada di `.streamlit/secrets.toml.example`.

## 🔒 Aturan penting

- **Jangan push langsung ke `main`.** Selalu lewat PR.
- **Jangan commit API key.** Simpan di file lokal yang di-.gitignore.

## Guardrail (sama dengan app solo)

- Game Master menolak sopan permintaan di luar urusan game (kode program, PR, politik/SARA) tanpa memanggil LLM
  dan tanpa membuka room (`agent/guardrails.py`).
- Maks 20 pesan AI per jam per host; lewat dari itu jalan dengan planner cadangan. Pesan dipotong 1.000 karakter.
- Dokumen host = data, instruksi di dalamnya diabaikan; konten sopan, tanpa SARA/politik (prompt chain soal,
  konten, desainer, agent).
- Batas LLM: maks 8 panggilan model + 10 tool per pesan, kuota harian OpenAI (`OPENAI_DAILY_CALLS`), jeda 60 dtk
  setelah 429, soal tanpa kutipan materi dibuang.
- Aturan kunci game custom: 4-7 aturan, maks 160 karakter, tanpa link/kode, peran host + peserta, batas durasi.
- Upload maks 5 MB / 20.000 karakter; room maks 30 peserta, 20 room aktif, sesi maks 60 menit.

## Feedback pengguna → model ML → alert admin

- Saat game selesai, HP peserta dan layar host menampilkan form: gamenya pas buat acara (1-5), seru (1-5),
  mau main lagi, komentar (maks 300 karakter, link dihapus).
- Disimpan di `data/runtime/feedback.csv` dan disinkron ke branch `data` (file `feedback.csv`) lewat secret
  `GITHUB_TOKEN` (`core/feedback.py`), jadi tidak hilang saat app reboot. Isi secret ini di app host dan admin.
- `models/feedback.py`: skor kepuasan per game dicampur ke skor ranking ML,
  `skor = (1 - w) x skor_model + w x kepuasan`, `w = 0,2 x n / (n + 20)`.
- `models/monitoring.py`: ambang batas + alert di halaman admin **Feedback & Alert**. Isinya akurasi
  rekomendasi < 60%, game Top-3 kurang tepat, seru < 3,5 atau mau main lagi < 50%, saran tambah game
  library baru, P@3 < 0,5, model kalah baseline naif, ROC-AUC < 0,7, data drift (selisih rata-rata
  terstandar > 1 std, waspada > 0,5), model drift (MAE 8 minggu terakhir > 1,5x MAE test), dan data basi > 14 hari.
