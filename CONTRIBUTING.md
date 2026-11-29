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

## 1. Alur harian (ulangi tiap mau ngerjain fitur)

### Langkah 1: update main dulu
```bash
git checkout main
git pull origin main
```

### Langkah 2: bikin branch baru
Format nama: **`peran/fitur-singkat`**, huruf kecil, pakai tanda `-`.

| Peran | Prefix | Contoh |
|---|---|---|
| Data Engineer | `data/` | `data/wikipedia-pageviews` |
| ML Engineer | `ml/` | `ml/baseline-model-tren` |
| GenAI Engineer | `genai/` | `genai/parser-pdf` |
| App Developer | `app/` | `app/room-kuis` |
| PM & QA | `qa/` | `qa/test-rules` |
| Laporan / docs | `docs/` | `docs/bab-data` |

```bash
git checkout -b genai/parser-pdf
```
Satu branch = satu fitur kecil. Jangan satu branch buat seminggu kerjaan, nanti conflict-nya gede.

### Langkah 3: ngoding + commit
```bash
git status                 # liat file apa aja yang berubah
git add core/documents.py  # atau `git add .` buat semua
git commit -m "genai: parser PDF dan DOCX di read_document"
```
Tips commit message: awali pakai peran, jelasin **apa** yang berubah. Commit sering-sering, kecil-kecil.

### Langkah 4: push branch
```bash
git push -u origin genai/parser-pdf     # pertama kali
git push                                # push berikutnya di branch yang sama
```

### Langkah 5: buka Pull Request (PR)
1. Buka repo di GitHub, bakal muncul tombol kuning **Compare & pull request**. Klik.
2. Pastikan arahnya `base: main` ← `compare: branch-lu`.
3. Isi template PR (apa yang diubah, cara ngecek).
4. Di kanan, **Reviewers** → pilih 1 teman (biasanya PM & QA atau pemilik file yang lu sentuh).
5. Klik **Create pull request**.

GitHub Actions otomatis jalanin `pytest`. Tunggu centang hijau ✅.

### Langkah 6: review & merge
- Reviewer: buka tab **Files changed**, kasih komentar atau **Approve**.
- Kalau ada revisi: benerin di branch yang sama, commit, `git push`. PR otomatis ke-update.
- Udah di-approve + test hijau → klik **Squash and merge** → **Delete branch**.

### Langkah 7: balik ke main
```bash
git checkout main
git pull origin main
git branch -d genai/parser-pdf     # hapus branch lokal yang udah di-merge
```

---

## 2. Sinkron sama main (pas teman udah merge duluan)

Kalau lagi kerja di branch dan `main` udah maju (teman merge PR), tarik update-nya ke branch lu:

```bash
git checkout genai/parser-pdf    # pastiin lagi di branch lu
git fetch origin
git merge origin/main
```
Kalau mulus, lanjut kerja / `git push`. Kalau muncul **CONFLICT**, lanjut ke bagian 3.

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
| Lupa bikin branch, udah ngoding di `main` (belum commit) | `git checkout -b peran/nama-fitur` (perubahan ikut pindah) |
| Udah commit di `main` lokal (belum push) | `git checkout -b peran/nama-fitur` lalu `git checkout main && git reset --hard origin/main` |
| Mau buang perubahan 1 file | `git restore nama-file` |
| Push ditolak "rejected / fetch first" | `git pull` dulu (atau `git merge origin/main`), beresin conflict, push lagi |
| Nggak sengaja commit API key | **Jangan cuma dihapus.** Kabarin PM, langsung ganti (revoke) key-nya di Google AI Studio / OpenAI |

🚫 **Jangan pernah** `git push --force` ke `main`, dan jangan force push ke branch teman.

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
