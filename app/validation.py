"""LLM ciktisina guvenilmez: her bulgu semaya ve diff'e karsi denetlenir."""
import logging
from collections import Counter

from pydantic import ValidationError

from app.diff import DiffLine, diff_lines
from app.models import DiffFile, Finding

logger = logging.getLogger(__name__)

MIN_CONFIDENCE = 0.5
MAX_FINDINGS = 50
_MAX_TITLE_LENGTH = 200
# Daha kisa parcalar (")", "else:") kodun herhangi bir yerinde eslesir, kanit sayilmaz.
_MIN_EVIDENCE_LENGTH = 4
_MIN_PARTIAL_LENGTH = 10

_FIELDS = (
    "file",
    "line_start",
    "line_end",
    "category",
    "severity",
    "title",
    "explanation",
    "evidence",
    "confidence",
)


def filter_findings(raw_findings: list, files: list[DiffFile]) -> list[Finding]:
    """Gecerli bulgulari dosya ve satira gore siralar ve kimlik verir."""
    lines_by_file = {file.path: diff_lines(file.patch) for file in files}
    dropped: Counter[str] = Counter()
    candidates: list[Finding] = []

    for raw in raw_findings:
        finding = _parse(raw)
        if finding is None:
            dropped["sema"] += 1
        elif finding.file not in lines_by_file:
            dropped["dosya"] += 1
        elif not _covers_visible_line(finding, lines_by_file[finding.file]):
            dropped["satir"] += 1
        elif not _has_evidence(finding, lines_by_file[finding.file]):
            dropped["kanit"] += 1
        elif finding.confidence < MIN_CONFIDENCE:
            dropped["dusuk_guven"] += 1
        else:
            candidates.append(finding)

    # Ayni sorun icin en guvenli bulgu kalir.
    kept: list[Finding] = []
    for finding in sorted(candidates, key=lambda item: -item.confidence):
        if any(_is_duplicate(finding, other) for other in kept):
            dropped["tekrar"] += 1
        elif len(kept) >= MAX_FINDINGS:
            dropped["sinir"] += 1
        else:
            kept.append(finding)

    if dropped:
        # Yalnizca sayilar; kod icerigi loga yazilmaz.
        logger.warning("Elenen bulgular: %s", dict(dropped))

    kept.sort(key=lambda item: (item.file, item.line_start, item.line_end))
    return [item.model_copy(update={"id": f"f-{index:03}"}) for index, item in enumerate(kept, 1)]


def _parse(raw) -> Finding | None:
    if not isinstance(raw, dict):
        return None
    data = {name: raw[name] for name in _FIELDS if name in raw}
    if isinstance(data.get("title"), str):
        data["title"] = data["title"].strip()[:_MAX_TITLE_LENGTH]
    for name in ("explanation", "evidence"):
        if isinstance(data.get(name), str):
            data[name] = data[name].strip()
    try:
        return Finding.model_validate({**data, "id": "f-000"})
    except ValidationError:
        return None


def _covers_visible_line(finding: Finding, lines: list[DiffLine]) -> bool:
    return any(
        line.number is not None and finding.line_start <= line.number <= finding.line_end
        for line in lines
    )


def _has_evidence(finding: Finding, lines: list[DiffLine]) -> bool:
    """Kanitin her satiri diff'te bulunmali; en az biri bulgu araliginda ya da silinmis olmali."""
    quoted = [part.strip() for part in finding.evidence.split("\n") if part.strip()]
    if not any(len(part) >= _MIN_EVIDENCE_LENGTH for part in quoted):
        return False

    anchored = False
    for part in quoted:
        matches = [line for line in lines if _matches(part, line.text.strip())]
        if not matches:
            return False
        if len(part) >= _MIN_EVIDENCE_LENGTH:
            anchored = anchored or any(
                line.number is None or finding.line_start <= line.number <= finding.line_end
                for line in matches
            )
    return anchored


def _matches(quoted: str, code: str) -> bool:
    return quoted == code or (len(quoted) >= _MIN_PARTIAL_LENGTH and quoted in code)


def _is_duplicate(first: Finding, second: Finding) -> bool:
    return (
        first.file == second.file
        and first.category == second.category
        and first.line_start <= second.line_end
        and second.line_start <= first.line_end
    )
