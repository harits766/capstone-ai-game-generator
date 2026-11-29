# Panduan Kerja Bareng di Repo Ini 🤝

Santai aja, ini panduan dari nol. Kalau bingung, tanya di grup sebelum maksa `--force` 😄

## 0. Sekali aja di awal

### a. Install Git & bikin akun GitHub
- Download Git: https://git-scm.com/downloads
- Set nama & email (samain sama akun GitHub lu):
  ```bash
  git config --global user.name "Nama Lu"
  git config --global user.email "email-github-lu@contoh.com"
  ```

### b. Terima undangan repo
Owner (Harits) bakal invite lu. Cek email atau buka https://github.com/notifications, klik **Accept invitation**. Tanpa ini lu nggak bisa push.

### c. Login Git di laptop
Cara paling gampang: install **GitHub CLI** (https://cli.github.com) lalu:
```bash
gh auth login     # pilih GitHub.com → HTTPS → Login with a web browser
```
Alternatif: pakai **GitHub Desktop** atau extension Git di **VS Code** (dia bakal minta login otomatis pas pertama push).

### d. Clone repo
```bash
git clone https://github.com/harits766/capstone-ai-game-generator.git
cd capstone-ai-game-generator
```
Terus ikutin "Mulai dalam 5 menit" di README (venv, install, pytest).

---

## 1. Branch tim: 1 peran = 1 branch

Repo ini punya 5 branch utama, satu per peran. Lu kerja di branch peran lu aja, gaya ngerjainnya bebas (mau commit kecil-kecil, mau bikin sub-branch sendiri, terserah).

| Peran | Branch |
|---|---|
| Data Engineer | `data-engineer` |
| ML Engineer | `ml-engineer` |
| GenAI Engineer | `genai-engineer` |
| App Developer | `app-developer` |
| PM & QA | `pm-qa` |

`main` = versi gabungan yang selalu bisa jalan. Isi branch peran masuk ke `main` lewat Pull Request.

### Pertama kali: pindah ke branch peran lu
```bash
git fetch origin
git checkout genai-engineer      # ganti sesuai peran lu
```

### Tiap mau mulai kerja
```bash
git checkout genai-engineer
git pull                         # ambil update terbaru branch lu
git merge origin/main            # ambil kerjaan tim lain yang udah masuk main (lihat bagian 2)
```

### Ngoding + commit + push
```bash
git status                       # liat file apa aja yang berubah
git add core/documents.py        # atau `git add .` buat semua
git commit -m "parser PDF dan DOCX di read_document"
git push
```
Commit sering-sering, kecil-kecil. Push minimal tiap selesai sesi kerja biar nggak ilang kalau laptop kenapa-napa.

### Setor ke main (buka Pull Request)
Kalau ada bagian yang udah jalan dan perlu dipakai tim lain (misal parser PDF udah beres), setor ke `main`:
1. Pastiin udah `git merge origin/main` dan `pytest -q` lulus, terus `git push`.
2. Buka repo di GitHub → **Pull requests** → **New pull request**.
3. Arahnya `base: main` ← `compare: genai-engineer`.
4. Isi template PR, pilih 1 **Reviewer** (biasanya PM & QA, atau pemilik file yang lu sentuh).
5. **Create pull request**. GitHub Actions otomatis jalanin `pytest`, tunggu centang hijau ✅.

### Review & merge
- Reviewer: buka tab **Files changed**, kasih komentar atau **Approve**.
- Ada revisi? Benerin di branch peran lu, commit, `git push`. PR otomatis ke-update.
- Udah di-approve + test hijau → klik **Create a merge commit** (bukan Squash). **Jangan hapus branch-nya**, branch peran dipake terus sampai akhir proyek.

Setor ke main jangan nunggu akhir minggu. Makin sering (misal tiap 2-3 hari), makin kecil conflict-nya.

### Kerja berdua di satu peran / mau eksperimen
Bebas bikin sub-branch dari branch peran lu, misal `genai-engineer/coba-rag`, terus merge balik ke `genai-engineer`. Yang masuk ke `main` tetap dari branch peran.

---

## 2. Sinkron sama main (pas tim lain udah setor duluan)

Kalau `main` udah maju (peran lain merge PR), tarik ke branch lu:

```bash
git checkout genai-engineer
git fetch origin
git merge origin/main
git push
```
Kalau mulus, lanjut kerja. Kalau muncul **CONFLICT**, lanjut ke bagian 3.

> Lakuin ini minimal tiap pagi sebelum mulai kerja, dan selalu sebelum buka PR.

---

## 3. Beresin conflict (jangan panik)

Conflict = lu dan teman ngubah baris yang sama. Git nggak tau mau pilih yang mana, jadi lu yang milih.

1. Liat file yang conflict:
   ```bash
   git status       # file bertanda "both modified"
   ```
2. Buka file-nya. Bakal ada tanda kayak gini:
   ```
   <<<<<<< HEAD
   versi punya lu
   =======
   versi dari main (punya teman)
   >>>>>>> origin/main
   ```
3. Edit jadi versi yang bener (bisa ambil salah satu, atau gabung dua-duanya). **Hapus** semua tanda `<<<<<<<`, `=======`, `>>>>>>>`.
   VS Code ngasih tombol *Accept Current / Accept Incoming / Accept Both*, itu ngebantu banget.
4. Jalanin test buat mastiin nggak rusak:
   ```bash
   pytest -q
   ```
5. Simpan hasilnya:
   ```bash
   git add nama-file-yang-conflict
   git commit -m "merge main, beresin conflict di core/config.py"
   git push
   ```

Bingung atau conflict-nya di file orang lain? Batalin dulu, terus tanya pemilik filenya:
```bash
git merge --abort
```

---

## 4. Penyelamat kalau salah langkah

| Masalah | Solusi |
|---|---|
| Lupa pindah branch, udah ngoding di `main` (belum commit) | `git stash`, `git checkout genai-engineer`, `git stash pop` |
| Udah commit di `main` lokal (belum push) | `git checkout genai-engineer && git merge main`, lalu `git checkout main && git reset --hard origin/main` |
| Mau buang perubahan 1 file | `git restore nama-file` |
| Push ditolak "rejected / fetch first" | `git pull` dulu (atau `git merge origin/main`), beresin conflict, push lagi |
| Nggak sengaja commit API key | **Jangan cuma dihapus.** Kabarin PM, langsung ganti (revoke) key-nya di Google AI Studio / OpenAI |

🚫 **Jangan pernah** `git push --force` ke `main`, dan jangan force push ke branch peran lain.

---

## 5. Aturan main tim

- `main` = selalu bisa jalan. Semua lewat PR, minimal 1 approval.
- Satu PR fokus satu hal, idealnya di bawah ~300 baris.
- Tulis test buat logika di `core/` (file `tests/test_<modul>.py`).
- Data mentah besar (>50 MB) jangan di-commit; simpan link/script-nya aja.
- Notebook: clear output yang gede sebelum commit biar diff-nya kebaca.
- Secrets cuma di `.streamlit/secrets.toml` (lokal) atau Streamlit Cloud Secrets.

---

## 6. Khusus owner (Harits): undang anggota & kunci main

### Undang anggota
1. Buka repo → **Settings** → **Collaborators** (menu kiri, bagian *Access*).
2. Klik **Add people**, ketik username GitHub / email teman, pilih orangnya → **Add**.
3. Ulangi buat 4 anggota. Mereka harus **Accept invitation** dulu.

Repo pribadi (akun personal) cuma punya satu level akses buat collaborator: bisa push. Makanya pasang aturan di bawah biar `main` aman.

### Lindungi branch main
**Settings** → **Rules** → **Rulesets** → **New ruleset** → **New branch ruleset**:
- Ruleset name: `lindungi-main`, Enforcement status: **Active**
- Target branches → **Add target** → **Include default branch**
- Centang **Restrict deletions** dan **Block force pushes**
- Centang **Require a pull request before merging** → Required approvals: **1**
- Centang **Require status checks to pass** → tambah check `pytest`
- **Create**

> Catatan: ruleset di repo **private** akun gratis kadang nggak diterapkan. Kalau repo-nya public, aman.
