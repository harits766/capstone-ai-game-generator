# 🎲 AI Game Generator

**Capstone Project Data Science & Generative AI · Celerates (26 Nov – 18 Des 2026)**

Rekomendasi game party berbasis tren dan pembuat soal otomatis dari materi acara. Host cerita soal acaranya + upload materi, sistem milih game yang lagi naik daun (data tren nyata), bikin soal dari materi, terus buka room yang dimainin bareng di HP.

> Detail lengkap ada di Project Plan (Google Doc tim). README ini fokus ke cara kerja di repo.

## 🚀 Mulai dalam 5 menit

```bash
git clone https://github.com/harits766/capstone-ai-game-generator.git
cd capstone-ai-game-generator

python -m venv .venv
# Windows:  .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate

pip install -r requirements-dev.txt
pytest -q                 # harus lulus semua
streamlit run app.py      # buka http://localhost:8501
```

API key (opsional): salin `.streamlit/secrets.toml.example` jadi `.streamlit/secrets.toml`, isi `GEMINI_API_KEY`. File itu **nggak ikut ke-commit**.

## 👥 Siapa pegang folder apa

| Peran | Folder / file utama | Output |
|---|---|---|
| Data Engineer | `core/real_sources.py`, `scripts/fetch_*.py`, `data/real/`, `notebooks/` | data tren + BGG, workflow mingguan, EDA |
| ML Engineer | `core/trend_model.py`, `core/appeal.py`, `scripts/train_model.py`, `models/` | 5 model + 2 baseline, model cold start, metrik |
| GenAI Engineer | `core/llm.py`, `core/agent.py`, `core/generator.py`, `core/documents.py` | agent Game Master + 7 tools, chain soal & desainer game |
| App Developer | `app.py`, `ui/`, `core/engine.py` | halaman Streamlit, room 5 mekanik, deploy |
| PM & QA | `core/config.py`, `core/rules.py`, `core/catalog.py`, `core/library.py`, `core/ground_truth.py`, `tests/`, `docs/` | aturan kunci, library Top-10, test, ground truth |

Tiap file punya docstring `Pemilik:` dan tanda `TODO(...)`. Cari kerjaan lu:

```bash
git grep -n "TODO(Data Engineer)"     # ganti sesuai peran lu
```

Boleh ngedit file orang lain kalau perlu, tapi kabarin pemiliknya dan minta dia yang review PR-nya.

## 📁 Struktur

```
app.py                 entry point Streamlit
core/                  logika inti (config, rules, data, model, agent, engine)
ui/                    halaman Streamlit (studio host, room HP)
scripts/               script tarik data & training (dijalankan manual / GitHub Actions)
data/real/             data mentah hasil tarik
data/processed/        data siap pakai model
models/                model .joblib + report JSON
notebooks/             EDA & eksperimen
docs/                  ground truth mingguan, catatan laporan
samples/               contoh materi acara buat testing
tests/                 pytest
```

## 🌿 Cara kerja bareng (ringkas)

Ada 5 branch utama, satu per peran: `data-engineer`, `ml-engineer`, `genai-engineer`, `app-developer`, `pm-qa`.

1. `git checkout genai-engineer` (branch peran lu), lalu `git pull`
2. `git merge origin/main` biar dapet kerjaan tim lain
3. Ngoding, `git add` + `git commit -m "..."`, `git push`
4. Bagian udah jalan? Buka Pull Request `branch-peran → main`, minta 1 teman review
5. Approve + test hijau → **Create a merge commit**, branch jangan dihapus

Panduan lengkap (sampai cara beresin conflict) ada di **[CONTRIBUTING.md](CONTRIBUTING.md)**.

## 🔒 Aturan penting

- **Jangan push langsung ke `main`.** Selalu lewat branch + PR.
- **Jangan commit API key.** Simpan di `.streamlit/secrets.toml` (udah di-.gitignore).
- Angka batas (jumlah aturan, pemain, ronde, dsb.) cuma diubah di `core/config.py`.
