"""devlens-ai: backend'in cagirdigi analiz servisi."""
import os
import time

from fastapi import FastAPI

from app.errors import ApiError, register_error_handlers
from app.models import AnalyzeRequest, AnalyzeResponse, DiffFile, ProviderName, SkippedFile, Usage
from app.providers.base import Provider
from app.providers.fake import FakeProvider

app = FastAPI(title="devlens-ai")
register_error_handlers(app)


def get_provider(name: ProviderName) -> Provider:
    if os.getenv("DEVLENS_FAKE_LLM") == "1":
        return FakeProvider()
    raise ApiError(501, "model_error", f"'{name}' provider henuz hazir degil", retryable=False)


def split_files(files: list[DiffFile]) -> tuple[list[DiffFile], list[SkippedFile]]:
    analyzable: list[DiffFile] = []
    skipped: list[SkippedFile] = []
    for file in files:
        if file.patch:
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
        findings=result.findings,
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
