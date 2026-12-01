"""LLM cagrilarinin arkasinda durdugu arayuz. LocalProvider da bunu uygulayacak."""
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models import AnalyzeRequest, DiffFile, PatchRequest


@dataclass(frozen=True)
class ProviderResult:
    findings: list  # dogrulanmamis ham bulgular; app.validation suzer ve kimlik verir
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class PatchResult:
    raw: dict  # dogrulanmamis ham yama; app.patching denetler
    model: str
    input_tokens: int
    output_tokens: int


class Provider(ABC):
    @abstractmethod
    def analyze(self, request: AnalyzeRequest, files: list[DiffFile]) -> ProviderResult:
        """files: istekteki dosyalardan analiz edilebilir olanlar (bos liste olabilir)."""

    @abstractmethod
    def patch(self, request: PatchRequest) -> PatchResult:
        """Bulgu icin ham yama onerisi."""
