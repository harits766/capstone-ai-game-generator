# 🚀 Onboarding App Developer

Panduan mulai buat peran **App Developer** (branch `app-developer`). Isinya urutan tugas, bukan kode jadi: cara bikinnya bebas, yang penting "selesai"-nya kecapai.

Waktu tinggal sedikit (kumpul **18 Des**), jadi fokusnya: **1 alur jalan dulu dari ujung ke ujung**, baru dilebarin.

## 0. Siapin dulu (± 30 menit)

```bash
git clone https://github.com/harits766/capstone-ai-game-generator.git
cd capstone-ai-game-generator
git checkout app-developer
git merge origin/main      # branch app-developer masih kosong, ini ngambil data dari main
git push
```
Baca dulu: `README.md`, `CONTRIBUTING.md`, bagian **Hand-off → App Developer** di `data_engineering/README.md`, dan job desk App Developer di Project Plan (Google Doc tim).

## Tugas awal (urut)

### 1. Kerangka Streamlit jalan di laptop
- **Mulai di:** `app.py` (root) + folder `ui/` (bikin sendiri), `requirements.txt` buat app.
- **Selesai kalau:** `streamlit run app.py` kebuka, ada navigasi ke halaman kosong: Chat, Buat Manual, Game Custom, Tren, Model, Room. Udah di-commit & push.

### 2. Tampilin katalog game dari data asli
- **Mulai di:** baca `data_engineering/catalog/games_catalog.json`.
- **Selesai kalau:** halaman "Buat Manual" nampilin 5 game library (nama, deskripsi, cara main, jumlah pemain, durasi), host bisa pilih 1 game + atur jumlah ronde & timer (pakai `default_timers_s` sebagai default). Batas dari aturan kunci dipatuhi: 2-30 pemain, 3-15 ronde, 10-120 detik/ronde.

### 3. Engine room 1 mekanik: Kuis Kilat (paling penting!)
- **Mulai di:** folder `room/` atau `core/room/` (bikin sendiri). Pisahin **logika game** (state, giliran, skor) dari **tampilan Streamlit**, biar bisa dites tanpa buka browser.
- **Soal:** pakai **soal dummy** (bikin `sample_questions.json` sendiri, ±5 soal pilihan ganda). Soal asli nanti dari GenAI, jadi sepakatin format JSON soalnya bareng GenAI Engineer.
- **Selesai kalau:** host bikin room → dapet kode room → 2 tab browser (anggep 2 HP) bisa join pakai nama → soal muncul bareng → jawab → skor kehitung (makin cepat makin gede) → papan skor di akhir.

### 4. Tampilan HP: link peserta, QR, timer
- **Selesai kalau:** host liat QR + link join, peserta buka dari HP (satu WiFi/hotspot) pakai link itu, timer hitung mundur keliatan di HP, layout enak di layar kecil. Tes minimal 3 HP beneran.

### 5. Deploy ke Streamlit Community Cloud
- **Selesai kalau:** ada link publik `*.streamlit.app` yang bisa dibuka tim, API key (kalau udah ada) disimpan di **Secrets** dashboard, **bukan** di repo. Buka PR `app-developer → main` pertama.

### 6. Baru lebarin: 4 mekanik lain + varian
- Tabu Kilat, Satu Frekuensi, Undercover, Gelombang Pikiran, plus varian survival & kubu. Pakai engine yang sama dari tugas 3, jangan copy-paste per game.
- Sambungin ke agent GenAI (`create_room`) dan skor dari ML kalau mereka udah setor ke `main`.

## Koordinasi sama peran lain

| Sama siapa | Yang perlu disepakatin |
|---|---|
| GenAI Engineer | format JSON soal, fungsi `create_room` dipanggil agent gimana |
| ML Engineer | format output skor/ranking Top-10 buat halaman Tren & Model |
| PM & QA | aturan kunci (batas pemain/ronde/timer), test buat engine room |

Belum ada output dari mereka? **Jangan nunggu.** Pakai data dummy dengan format yang udah disepakatin, nanti tinggal diganti.

## Kalau mentok: nanya yang spesifik

Nanya yang bagus = **apa yang mau dicapai + apa yang udah dicoba + error/hasilnya**. Contoh:

- "Gue nyimpen state room di `st.session_state`, tapi tab kedua nggak liat pemain yang join di tab pertama. Gimana cara bikin state yang kebagi antar-HP di Streamlit?"
- "Timer gue pakai `time.sleep` di loop, tapi halamannya nge-freeze. Enaknya refresh otomatis tiap detik pakai apa?"
- "Format soal yang gue pakai `{question, options[4], answer_index}`. GenAI oke nggak pakai format ini?"
- "Deploy gagal di Streamlit Cloud, error-nya `ModuleNotFoundError: qrcode`. `requirements.txt` gue taro di root, kurang apa?"
- "Skor kuis gue `max(0, 1000 - detik*50)`. Ini cukup adil buat 15 detik per soal atau ada saran?"

Hindari nanya "repo jadinya mana?" atau "bikinin dong": kerjaan tiap peran dibangun di branch masing-masing, dan yang dinilai itu kontribusi lu sendiri. 💪
