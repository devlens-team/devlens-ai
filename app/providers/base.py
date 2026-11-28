"""LLM cagrilarinin arkasinda durdugu arayuz. GeminiProvider ve LocalProvider bunu uygulayacak."""
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models import AnalyzeRequest, DiffFile, Finding


@dataclass(frozen=True)
class ProviderResult:
    findings: list[Finding]
    model: str
    input_tokens: int
    output_tokens: int


class Provider(ABC):
    @abstractmethod
    def analyze(self, request: AnalyzeRequest, files: list[DiffFile]) -> ProviderResult:
        """files: istekteki dosyalardan analiz edilebilir olanlar (bos liste olabilir)."""
