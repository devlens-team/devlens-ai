"""Gemini API ile analiz."""
import json
import logging
from typing import get_args

import httpx
import httpx2
from google import genai
from google.genai import errors, types

from app.config import GeminiSettings
from app.errors import ApiError
from app.models import AnalyzeRequest, Category, DiffFile, Severity
from app.prompts import SYSTEM_PROMPTS, build_user_prompt
from app.providers.base import Provider, ProviderResult

logger = logging.getLogger(__name__)

_TIMEOUT_ERRORS = (httpx.TimeoutException, httpx2.TimeoutException)
_TRANSPORT_ERRORS = (httpx.TransportError, httpx2.TransportError)

_FINDING_PROPERTIES = {
    "file": {"type": "string"},
    "line_start": {"type": "integer"},
    "line_end": {"type": "integer"},
    "category": {"type": "string", "enum": list(get_args(Category))},
    "severity": {"type": "string", "enum": list(get_args(Severity))},
    "title": {"type": "string"},
    "explanation": {"type": "string"},
    "evidence": {"type": "string"},
    "confidence": {"type": "number"},
}

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": _FINDING_PROPERTIES,
                "required": list(_FINDING_PROPERTIES),
            },
        }
    },
    "required": ["findings"],
}


def create_client(settings: GeminiSettings) -> genai.Client:
    # SDK tekrar denemesi kapali birakilir: tekrar karari retryable bayragiyla backend'indir.
    return genai.Client(
        api_key=settings.api_key,
        http_options=types.HttpOptions(timeout=settings.timeout_seconds * 1000),
    )


class GeminiProvider(Provider):
    def __init__(self, client: genai.Client, model: str, fallback_models: tuple[str, ...] = ()):
        self._client = client
        self._model = model
        # Denenme sirasi; ayni ad iki kez denenmez.
        self._models = list(dict.fromkeys((model, *fallback_models)))

    def analyze(self, request: AnalyzeRequest, files: list[DiffFile]) -> ProviderResult:
        system_prompt = SYSTEM_PROMPTS.get(request.prompt_version)
        if system_prompt is None:
            raise ApiError(422, "invalid_request", "Bilinmeyen prompt_version", retryable=False)
        if not files:
            return ProviderResult(findings=[], model=self._model, input_tokens=0, output_tokens=0)

        model, response = self._generate(system_prompt, build_user_prompt(request, files))
        usage = response.usage_metadata
        return ProviderResult(
            findings=_read_findings(response),
            model=model,
            input_tokens=(usage and usage.prompt_token_count) or 0,
            output_tokens=((usage and usage.candidates_token_count) or 0)
            + ((usage and usage.thoughts_token_count) or 0),
        )

    def _generate(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[str, types.GenerateContentResponse]:
        """Yanit veren modelin adi ve yaniti.

        Asil model gecici bir hata verirse (yogunluk, istek siniri, zaman asimi) yedekler sirayla
        denenir. Hicbiri yanit vermezse asil modelin hatasi doner.
        """
        first_failure: ApiError | None = None
        for model in self._models:
            try:
                return model, self._call(model, system_prompt, user_prompt)
            except ApiError as error:
                # Asil modeldeki kalici hata (anahtar, model adi) yedekle gizlenmez.
                if first_failure is None and not error.retryable:
                    raise
                first_failure = first_failure or error
                logger.warning("Model %s yanit veremedi: %s", model, error.message)
        raise first_failure

    def _call(self, model: str, system_prompt: str, user_prompt: str) -> types.GenerateContentResponse:
        try:
            return self._client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_json_schema=RESPONSE_SCHEMA,
                ),
            )
        except errors.APIError as error:
            # Ayrinti yalnizca sunucu loguna; yanitta durum kodu yeterli.
            logger.warning("Gemini hatasi %s %s %s: %s", model, error.code, error.status, error.message)
            raise _from_api_error(error.code) from error
        except _TIMEOUT_ERRORS as error:
            raise ApiError(504, "timeout", "Gemini zamaninda yanit vermedi", retryable=True) from error
        except _TRANSPORT_ERRORS as error:
            logger.warning("Gemini baglanti hatasi: %s", type(error).__name__)
            raise ApiError(502, "model_error", "Gemini'ye baglanilamadi", retryable=True) from error


def _from_api_error(status: int) -> ApiError:
    if status == 429:
        return ApiError(429, "rate_limited", "Gemini istek siniri asildi", retryable=True)
    if status in (408, 504):
        return ApiError(504, "timeout", "Gemini zamaninda yanit vermedi", retryable=True)
    if status >= 500:
        return ApiError(502, "model_error", f"Gemini gecici hata verdi (HTTP {status})", retryable=True)
    return ApiError(
        502,
        "model_error",
        f"Gemini istegi reddetti (HTTP {status}). API anahtarini ve model adini kontrol edin.",
        retryable=False,
    )


def _read_findings(response: types.GenerateContentResponse) -> list:
    candidate = response.candidates[0] if response.candidates else None
    if candidate is None:
        raise ApiError(502, "model_error", "Gemini yanit uretmedi (istek engellenmis olabilir)", retryable=False)
    if candidate.finish_reason not in (None, types.FinishReason.STOP):
        raise ApiError(
            502,
            "model_error",
            f"Gemini yaniti tamamlamadi ({candidate.finish_reason.value})",
            retryable=False,
        )
    try:
        findings = json.loads(response.text or "")["findings"]
    except (ValueError, KeyError, TypeError) as error:
        raise ApiError(502, "model_error", "Gemini yaniti beklenen JSON degil", retryable=True) from error
    if not isinstance(findings, list):
        raise ApiError(502, "model_error", "Gemini yaniti beklenen JSON degil", retryable=True)
    return findings
