"""Feedback peserta & host: simpan lokal + sinkron ke branch `data` di GitHub (seperti app solo).

Streamlit Cloud menghapus file lokal saat app restart. Supaya feedback tidak hilang:
- tiap feedback ditulis ke data/runtime/feedback.csv (cepat), lalu
- disinkronkan ke GitHub (branch `data`, file feedback.csv) di thread latar,
- saat app baru nyala, file lokal diisi ulang dari GitHub.
Butuh secret GITHUB_TOKEN (fine-grained, Contents: Read and write untuk repo tim).
Tanpa token, feedback hanya lokal (tetap jalan, tapi hilang saat restart).
Tidak boleh import streamlit.
"""
from __future__ import annotations

import base64
import csv
import io
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
LOCAL_PATH = ROOT / "data" / "runtime" / "feedback.csv"
REMOTE_FILE = "feedback.csv"
DEFAULT_REPO = "harits766/capstone-ai-game-generator"
API = "https://api.github.com"
MAX_COMMENT_CHARS = 300
FIELDS = ("feedback_id", "timestamp", "room_code", "game_id", "game_title", "mechanic", "is_custom",
          "role", "players", "rec_rank", "tepat", "seru", "main_lagi", "komentar")


@dataclass
class Feedback:
    room_code: str
    game_id: str
    game_title: str
    mechanic: str
    role: str  # host / peserta
    tepat: int  # 1-5: game cocok untuk acara ini?
    seru: int  # 1-5
    main_lagi: bool
    komentar: str = ""
    players: int = 0
    rec_rank: int = 0  # peringkat game di ranking ML saat feedback (0 = tidak diketahui)
    is_custom: bool = False
    feedback_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))

    def __post_init__(self) -> None:
        for name in ("tepat", "seru"):
            value = int(getattr(self, name))
            if not 1 <= value <= 5:
                raise ValueError(f"{name} harus 1-5.")
            setattr(self, name, value)
        if self.role not in ("host", "peserta"):
            raise ValueError("role harus host atau peserta.")
        self.komentar = clean_comment(self.komentar)

    def row(self) -> dict[str, str]:
        d = asdict(self)
        d["main_lagi"] = int(bool(self.main_lagi))
        d["is_custom"] = int(bool(self.is_custom))
        return {k: str(d[k]) for k in FIELDS}


def clean_comment(text: str) -> str:
    """Guardrail komentar: tanpa link/HTML, satu baris, maks 300 karakter."""
    t = re.sub(r"<[^>]*>", " ", str(text or ""))
    t = re.sub(r"https?://\S+|www\.\S+", "[link dihapus]", t, flags=re.I)
    return " ".join(t.split())[:MAX_COMMENT_CHARS]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def merge_csv(remote: str | None, local: str) -> str:
    """Gabung baris unik berdasarkan feedback_id (kolom pertama)."""
    rows: dict[str, dict] = {}
    for text in (remote or "", local or ""):
        if text.strip():
            for r in csv.DictReader(io.StringIO(text)):
                if r.get("feedback_id"):
                    rows.setdefault(r["feedback_id"], r)
    return _to_csv(list(rows.values()))


def _to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in FIELDS})
    return buf.getvalue()


class FeedbackStore:
    """Penyimpan feedback. secrets: GITHUB_TOKEN, GITHUB_REPO, DATA_BRANCH (opsional)."""

    def __init__(self, secrets: dict[str, str] | None = None, path: Path | None = None,
                 http: Callable | None = None):
        s = secrets or {}
        self.token = s.get("GITHUB_TOKEN", "")
        self.repo = s.get("GITHUB_REPO", DEFAULT_REPO)
        self.branch = s.get("DATA_BRANCH", "data")
        self.path = path or LOCAL_PATH
        self._http = http
        self._lock = threading.Lock()
        self._dirty = threading.Event()
        self._worker: threading.Thread | None = None
        self.status = {"last_sync": None, "last_error": None, "pulled": False, "last_pull": 0.0}

    # ------------------------------------------------------------- publik
    @property
    def backend(self) -> str:
        return f"GitHub {self.repo}@{self.branch}" if self.token else "lokal (hilang saat restart)"

    def add(self, fb: Feedback) -> str:
        """Simpan feedback. Hasil: "github" (tersimpan permanen), "antre" (GitHub gagal, dicoba
        ulang di latar), atau "lokal" (tanpa GITHUB_TOKEN, hilang saat app reboot)."""
        self.pull_once()
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            with self.path.open("a", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
                if new:
                    w.writeheader()
                w.writerow(fb.row())
        if not self.token:
            return "lokal"
        if self.push():
            return "github"
        self.schedule_sync()  # coba lagi di latar
        return "antre"

    def rows(self, max_age: float | None = None) -> list[dict[str, str]]:
        """max_age: tarik ulang dari GitHub bila tarikan terakhir lebih tua dari ini (detik).
        App admin memakai ini karena feedback ditulis oleh app host (proses lain)."""
        self.pull_once()
        if max_age is not None:
            self.refresh(max_age)
        with self._lock:
            if not self.path.exists():
                return []
            with self.path.open(encoding="utf-8", newline="") as fh:
                return list(csv.DictReader(fh))

    def frame(self, max_age: float | None = None):
        import pandas as pd

        rows = self.rows(max_age)
        df = pd.DataFrame(rows, columns=list(FIELDS))
        for col in ("tepat", "seru", "main_lagi", "players", "rec_rank", "is_custom"):
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        return df

    # ------------------------------------------------------------ GitHub
    def _requests(self):
        if self._http is not None:
            return self._http
        import requests

        return requests

    def _get_remote(self) -> tuple[str | None, str | None]:
        r = self._requests().get(f"{API}/repos/{self.repo}/contents/{REMOTE_FILE}",
                                 params={"ref": self.branch}, headers=_headers(self.token), timeout=15)
        if r.status_code == 404:
            return None, None
        r.raise_for_status()
        j = r.json()
        return base64.b64decode(j["content"]).decode("utf-8"), j["sha"]

    def _ensure_branch(self) -> None:
        rq, h = self._requests(), _headers(self.token)
        if rq.get(f"{API}/repos/{self.repo}/branches/{self.branch}", headers=h, timeout=15).status_code == 200:
            return
        default = rq.get(f"{API}/repos/{self.repo}", headers=h, timeout=15).json()["default_branch"]
        sha = rq.get(f"{API}/repos/{self.repo}/git/ref/heads/{default}", headers=h,
                     timeout=15).json()["object"]["sha"]
        rq.post(f"{API}/repos/{self.repo}/git/refs", headers=h,
                json={"ref": f"refs/heads/{self.branch}", "sha": sha}, timeout=15)

    def pull_once(self) -> None:
        """Isi file lokal dari GitHub saat app baru nyala (sekali per proses)."""
        if self.status["pulled"]:
            return
        self.status["pulled"] = True
        self._pull()

    def refresh(self, max_age: float = 0.0) -> None:
        if time.time() - self.status["last_pull"] >= max_age:
            self._pull()

    def _pull(self) -> None:
        if not self.token:
            return
        self.status["last_pull"] = time.time()
        try:
            text, _ = self._get_remote()
            if text:
                with self._lock:
                    local = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    self.path.write_text(merge_csv(text, local), encoding="utf-8")
        except Exception as exc:  # jaringan gagal: tetap jalan lokal
            self.status["last_error"] = f"pull: {type(exc).__name__}"

    def push(self) -> bool:
        if not self.token or not self.path.exists():
            return False
        with self._lock:
            local = self.path.read_text(encoding="utf-8")
        for _ in range(3):
            try:
                self._ensure_branch()
                remote, sha = self._get_remote()
                merged = merge_csv(remote, local)
                if remote == merged:
                    return True
                body = {"message": "data: feedback pengguna", "branch": self.branch,
                        "content": base64.b64encode(merged.encode("utf-8")).decode()}
                if sha:
                    body["sha"] = sha
                r = self._requests().put(f"{API}/repos/{self.repo}/contents/{REMOTE_FILE}",
                                         headers=_headers(self.token), json=body, timeout=20)
                if r.status_code in (409, 422):  # sha basi, ada penulis lain
                    time.sleep(1)
                    continue
                r.raise_for_status()
                with self._lock:
                    self.path.write_text(merged, encoding="utf-8")
                self.status.update(last_sync=time.strftime("%Y-%m-%d %H:%M:%S"), last_error=None)
                return True
            except Exception as exc:
                self.status["last_error"] = f"push: {type(exc).__name__} {str(exc)[:80]}"
                time.sleep(1)
        return False

    def _loop(self) -> None:
        while True:
            self._dirty.wait()
            time.sleep(5)  # kumpulkan beberapa feedback dulu
            self._dirty.clear()
            self.push()

    def schedule_sync(self) -> None:
        if not self.token:
            return
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._loop, daemon=True, name="feedback-sync")
            self._worker.start()
        self._dirty.set()
