"""devlens-ai: backend'in cagirdigi analiz servisi."""
import time
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI

from app.config import GeminiSettings, fake_llm_enabled, gemini_settings, load_env_file
from app.errors import ApiError, register_error_handlers
from app.models import AnalyzeRequest, AnalyzeResponse, DiffFile, ProviderName, SkippedFile, Usage
from app.providers.base import Provider
from app.providers.fake import FakeProvider
from app.providers.gemini import GeminiProvider, create_client
from app.validation import filter_findings

# Tek istekte modele gonderilecek diff boyutu siniri (karakter; kabaca 100 bin token).
MAX_DIFF_CHARS = 400_000


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_env_file()
    yield


app = FastAPI(title="devlens-ai", lifespan=lifespan)
register_error_handlers(app)


@lru_cache(maxsize=1)
def _gemini_provider(settings: GeminiSettings) -> GeminiProvider:
    return GeminiProvider(create_client(settings), settings.model, settings.fallback_models)


def get_provider(name: ProviderName) -> Provider:
    if fake_llm_enabled():
        return FakeProvider()
    if name == "gemini":
        settings = gemini_settings()
        if not settings.api_key:
            raise ApiError(503, "model_error", "GEMINI_API_KEY tanimli degil", retryable=False)
        return _gemini_provider(settings)
    raise ApiError(501, "model_error", f"'{name}' provider henuz hazir degil", retryable=False)


def split_files(files: list[DiffFile]) -> tuple[list[DiffFile], list[SkippedFile]]:
    analyzable: list[DiffFile] = []
    skipped: list[SkippedFile] = []
    used = 0
    for file in files:
        if file.patch:
            if used + len(file.patch) > MAX_DIFF_CHARS:
                skipped.append(SkippedFile(path=file.path, reason="token_limit"))
            else:
                used += len(file.patch)
                analyzable.append(file)
        elif file.truncated:
            skipped.append(SkippedFile(path=file.path, reason="too_large"))
        elif file.status in ("added", "modified"):
            skipped.append(SkippedFile(path=file.path, reason="binary"))
        # Icerigi degismeden silinen veya yeniden adlandirilan dosyada analiz edilecek satir yoktur.
    return analyzable, skipped


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "UP"}


@app.post("/v1/analyze")
def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    provider = get_provider(request.provider)
    analyzable, skipped = split_files(request.files)

    started = time.perf_counter()
    result = provider.analyze(request, analyzable)
    latency_ms = int((time.perf_counter() - started) * 1000)

    return AnalyzeResponse(
        head_sha=request.head_sha,
        findings=filter_findings(result.findings, analyzable),
        skipped_files=skipped,
        model=result.model,
        provider=request.provider,
        prompt_version=request.prompt_version,
        usage=Usage(
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=latency_ms,
        ),
    )
