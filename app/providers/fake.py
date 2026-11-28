"""LLM cagirmadan sabit bicimli bulgu ureten provider. Yalnizca entegrasyon ve test icindir."""
from app.diff import new_file_lines
from app.models import AnalyzeRequest, DiffFile
from app.providers.base import Provider, ProviderResult


class FakeProvider(Provider):
    def analyze(self, request: AnalyzeRequest, files: list[DiffFile]) -> ProviderResult:
        return ProviderResult(
            findings=self._first_added_line(files),
            model="fake",
            input_tokens=0,
            output_tokens=0,
        )

    def _first_added_line(self, files: list[DiffFile]) -> list[dict]:
        for file in files:
            for line in new_file_lines(file.patch):
                # Cok kisa satirlar kanit denetiminden gecmez.
                if line.added and len(line.text.strip()) >= 4:
                    return [
                        {
                            "file": file.path,
                            "line_start": line.number,
                            "line_end": line.number,
                            "category": "other",
                            "severity": "low",
                            "title": "[SAHTE] Ornek bulgu",
                            "explanation": "Bu bulgu gercek bir analiz degildir; entegrasyonu denemek icin uretildi.",
                            "evidence": line.text.strip(),
                            "confidence": 0.5,
                        }
                    ]
        return []
