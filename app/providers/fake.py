"""LLM cagirmadan sabit bicimli bulgu ureten provider. Yalnizca entegrasyon ve test icindir."""
from app.diff import new_file_lines
from app.models import AnalyzeRequest, DiffFile, PatchRequest
from app.providers.base import PatchResult, Provider, ProviderResult


class FakeProvider(Provider):
    def patch(self, request: PatchRequest) -> PatchResult:
        """Kanitin ilk satirinin sonuna isaret ekler; kanit dosyada bulunamazsa yama onermez."""
        line = next((part for part in request.finding.evidence.split("\n") if part.strip()), "")
        target = next((file for file in request.file_contents if file.path == request.finding.file), None)
        found = None
        if target and line.strip():
            found = next((row for row in target.content.split("\n") if line.strip() in row), None)
        if found is None or target.content.count(found) != 1:
            raw = {
                "status": "no_patch",
                "reason": "[SAHTE] Kanit dosyada tek bir satirla eslesmedi.",
                "edits": [],
                "new_files": [],
                "explanation": "[SAHTE] Yama onerilmedi.",
            }
        else:
            raw = {
                "status": "ok",
                "edits": [
                    {"path": target.path, "search": found, "replace": f"{found}  # [SAHTE] DevLens"}
                ],
                "new_files": [],
                "explanation": "[SAHTE] Bu gercek bir duzeltme degildir; entegrasyonu denemek icin uretildi.",
            }
        return PatchResult(raw=raw, model="fake", input_tokens=0, output_tokens=0)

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
