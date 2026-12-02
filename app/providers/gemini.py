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
from app.models import AnalyzeRequest, Category, DiffFile, PatchRequest, Severity
from app.prompts import PATCH_PROMPTS, SYSTEM_PROMPTS, build_patch_prompt, build_user_prompt
from app.providers.base import PatchResult, Provider, ProviderResult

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

_EDIT_PROPERTIES = {
    "path": {"type": "string"},
    "search": {"type": "string"},
    "replace": {"type": "string"},
}
_NEW_FILE_PROPERTIES = {"path": {"type": "string"}, "content": {"type": "string"}}

PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "no_patch"]},
        "reason": {"type": "string"},
        "edits": {
            "type": "array",
            "items": {"type": "object", "properties": _EDIT_PROPERTIES, "required": list(_EDIT_PROPERTIES)},
        },
        "new_files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": _NEW_FILE_PROPERTIES,
                "required": list(_NEW_FILE_PROPERTIES),
            },
        },
        "explanation": {"type": "string"},
    },
    "required": ["status", "edits", "new_files", "explanation"],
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
        order = self._order(request.model)
        if not files:
            return ProviderResult(findings=[], model=order[0], input_tokens=0, output_tokens=0)

        model, response = self._generate(
            system_prompt, build_user_prompt(request, files), RESPONSE_SCHEMA, order
        )
        input_tokens, output_tokens = _tokens(response)
        return ProviderResult(
            findings=_read_json(response, "findings", list),
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def patch(self, request: PatchRequest) -> PatchResult:
        system_prompt = PATCH_PROMPTS.get(request.prompt_version)
        if system_prompt is None:
            raise ApiError(422, "invalid_request", "Bilinmeyen prompt_version", retryable=False)
        model, response = self._generate(
            system_prompt, build_patch_prompt(request), PATCH_SCHEMA, self._order(request.model)
        )
        input_tokens, output_tokens = _tokens(response)
        return PatchResult(
            raw=_read_json(response, None, dict),
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    @property
    def models(self) -> list[str]:
        """Secilebilecek modeller; ilki varsayilan."""
        return list(self._models)

    def _order(self, preferred: str | None) -> list[str]:
        """Denenme sirasi: secilen model once, kalanlar yedek olarak."""
        if preferred is None:
            return self._models
        if preferred not in self._models:
            raise ApiError(422, "invalid_request", "Bilinmeyen model", retryable=False)
        return [preferred, *(model for model in self._models if model != preferred)]

    def _generate(
        self, system_prompt: str, user_prompt: str, schema: dict, order: list[str]
    ) -> tuple[str, types.GenerateContentResponse]:
        """Yanit veren modelin adi ve yaniti.

        Asil model gecici bir hata verirse (yogunluk, istek siniri, zaman asimi) yedekler sirayla
        denenir. Hicbiri yanit vermezse asil modelin hatasi doner.
        """
        first_failure: ApiError | None = None
        for model in order:
            try:
                return model, self._call(model, system_prompt, user_prompt, schema)
            except ApiError as error:
                # Asil modeldeki kalici hata (anahtar, model adi) yedekle gizlenmez.
                if first_failure is None and not error.retryable:
                    raise
                first_failure = first_failure or error
                logger.warning("Model %s yanit veremedi: %s", model, error.message)
        raise first_failure

    def _call(
        self, model: str, system_prompt: str, user_prompt: str, schema: dict
    ) -> types.GenerateContentResponse:
        try:
            return self._client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_json_schema=schema,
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


def _tokens(response: types.GenerateContentResponse) -> tuple[int, int]:
    usage = response.usage_metadata
    return (
        (usage and usage.prompt_token_count) or 0,
        ((usage and usage.candidates_token_count) or 0) + ((usage and usage.thoughts_token_count) or 0),
    )


def _read_json(response: types.GenerateContentResponse, key: str | None, expected: type):
    """Yanittaki JSON (key verilirse onun altindaki deger); beklenen turde degilse hata."""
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
        value = json.loads(response.text or "")
        if key is not None:
            value = value[key]
    except (ValueError, KeyError, TypeError) as error:
        raise ApiError(502, "model_error", "Gemini yaniti beklenen JSON degil", retryable=True) from error
    if not isinstance(value, expected):
        raise ApiError(502, "model_error", "Gemini yaniti beklenen JSON degil", retryable=True)
    return value
