"""Ortam degiskenleri. .env dosyasi servis acilirken yuklenir (bkz. app.main)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"
# Asil model yogunken sirayla denenir.
DEFAULT_GEMINI_FALLBACK_MODELS = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"
DEFAULT_GEMINI_TIMEOUT_SECONDS = 90


def load_env_file() -> None:
    # Terminalde onceden tanimlanan degiskenler .env'dekilere gore onceliklidir.
    load_dotenv(ENV_FILE)


@dataclass(frozen=True)
class GeminiSettings:
    api_key: str = field(repr=False)  # log ve hata ciktilarina anahtar dusmesin
    model: str
    timeout_seconds: int
    fallback_models: tuple[str, ...] = ()


def gemini_settings() -> GeminiSettings:
    timeout = os.getenv("GEMINI_TIMEOUT_SECONDS", "").strip()
    fallbacks = os.getenv("GEMINI_FALLBACK_MODELS", "").strip() or DEFAULT_GEMINI_FALLBACK_MODELS
    return GeminiSettings(
        api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        model=os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL,
        timeout_seconds=int(timeout) if timeout else DEFAULT_GEMINI_TIMEOUT_SECONDS,
        fallback_models=()
        if fallbacks.lower() == "none"
        else tuple(name.strip() for name in fallbacks.split(",") if name.strip()),
    )


def fake_llm_enabled() -> bool:
    return os.getenv("DEVLENS_FAKE_LLM", "").strip() == "1"
