"""LLMRouter: urutan model Gemini -> OpenAI, output terstruktur, dan pengaman pemakaian.

Pengaman API key & kuota:
- Key dibaca dari dict `keys` (isi st.secrets) yang dioper integrations.py, tidak
  pernah ditulis ke log atau dikirim ke UI.
- Gemini (gratis) dicoba lebih dulu. OpenAI (berbayar) hanya cadangan dan dibatasi
  OPENAI_DAILY_CALLS panggilan per hari (default 150) per proses.
- Model yang kena rate limit (429) didinginkan 60 detik supaya pesan berikutnya
  langsung ke model cadangan.
- Timeout per panggilan dan batas token keluaran.
Tidak boleh import streamlit.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, TypeVar

log = logging.getLogger(__name__)
T = TypeVar("T")

DEFAULT_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
TIMEOUT_SECONDS = 45
MAX_OUTPUT_TOKENS = 4096
COOLDOWN_SECONDS = 60


class LLMUnavailable(RuntimeError):
    """Tidak ada model yang bisa dipakai (tanpa key, kuota habis, atau semua gagal)."""


def is_rate_limit(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(k in text for k in ("429", "rate limit", "ratelimit", "quota", "resource_exhausted",
                                   "resourceexhausted", "too many requests"))


@dataclass
class ModelSpec:
    provider: str  # "gemini" / "openai"
    name: str


@dataclass
class LLMRouter:
    keys: dict[str, str] = field(default_factory=dict)
    clock: Any = time.time

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._cooldown: dict[str, float] = {}
        self._openai_day = date.today().isoformat()
        self._openai_calls = 0
        self.last_model = ""
        self.last_errors: list[str] = []

    # ------------------------------------------------------------ konfigurasi
    @property
    def has_any(self) -> bool:
        return bool(self.keys.get("GEMINI_API_KEY") or self.keys.get("OPENAI_API_KEY"))

    def openai_daily_limit(self) -> int:
        try:
            return int(self.keys.get("OPENAI_DAILY_CALLS", 150))
        except (TypeError, ValueError):
            return 150

    def specs(self) -> list[ModelSpec]:
        """Model yang boleh dicoba, urut prioritas, tanpa yang sedang didinginkan."""
        out: list[ModelSpec] = []
        if self.keys.get("GEMINI_API_KEY"):
            names = [self.keys.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODELS[0],
                     self.keys.get("GEMINI_FALLBACK_MODEL") or DEFAULT_GEMINI_MODELS[1]]
            out += [ModelSpec("gemini", n) for n in dict.fromkeys(names) if n]
        if self.keys.get("OPENAI_API_KEY") and self._openai_budget_ok():
            out.append(ModelSpec("openai", self.keys.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL))
        now = self.clock()
        ready = [s for s in out if self._cooldown.get(s.name, 0) <= now]
        return ready or out[-1:]

    def status(self) -> str:
        specs = self.specs()
        if not specs:
            return "tanpa LLM (planner cadangan)"
        return " -> ".join(f"{s.provider}:{s.name}" for s in specs)

    # ------------------------------------------------------------ model
    def chat_model(self, spec: ModelSpec, temperature: float = 0.4):
        if spec.provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=spec.name, google_api_key=self.keys["GEMINI_API_KEY"],
                temperature=temperature, max_output_tokens=MAX_OUTPUT_TOKENS,
                timeout=TIMEOUT_SECONDS, max_retries=0)
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=spec.name, api_key=self.keys["OPENAI_API_KEY"],
                          temperature=temperature, max_tokens=MAX_OUTPUT_TOKENS,
                          timeout=TIMEOUT_SECONDS, max_retries=1)

    def chat_models(self, temperature: float = 0.4) -> list[tuple[ModelSpec, Any]]:
        return [(s, self.chat_model(s, temperature)) for s in self.specs()]

    # ------------------------------------------------------------ panggilan
    def structured(self, schema: type[T], system: str, prompt: str,
                   temperature: float = 0.5) -> T:
        """Output terstruktur (Pydantic) dengan fallback antar model. Gagal semua -> LLMUnavailable."""
        errors: list[str] = []
        for spec in self.specs():
            try:
                self.before_call(spec)
                model = self.chat_model(spec, temperature).with_structured_output(schema)
                obj = model.invoke([("system", system), ("human", prompt)])
                if obj is not None:
                    self.last_model = f"{spec.provider}:{spec.name}"
                    self.last_errors = errors
                    return obj
                errors.append(f"{spec.name}: hasil kosong")
            except Exception as exc:  # jaringan, kuota, schema tidak cocok
                self.after_error(spec, exc)
                errors.append(f"{spec.name}: {type(exc).__name__}")
        self.last_errors = errors
        raise LLMUnavailable("; ".join(errors) or "tidak ada API key LLM")

    def before_call(self, spec: ModelSpec) -> None:
        if spec.provider == "openai":
            with self._lock:
                self._roll_day()
                if self._openai_calls >= self.openai_daily_limit():
                    raise LLMUnavailable("batas harian OpenAI tercapai")
                self._openai_calls += 1

    def after_error(self, spec: ModelSpec, exc: Exception) -> None:
        log.warning("LLM %s gagal: %s", spec.name, type(exc).__name__)
        if is_rate_limit(exc):
            self._cooldown[spec.name] = self.clock() + COOLDOWN_SECONDS

    # ------------------------------------------------------------ internal
    def _roll_day(self) -> None:
        today = date.today().isoformat()
        if today != self._openai_day:
            self._openai_day, self._openai_calls = today, 0

    def _openai_budget_ok(self) -> bool:
        with self._lock:
            self._roll_day()
            return self._openai_calls < self.openai_daily_limit()
