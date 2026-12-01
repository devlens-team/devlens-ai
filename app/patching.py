"""LLM'in yama onerisine guvenilmez: her edit verilen dosyalara uygulanarak denetlenir.

Uygulanamayan bir yama hata sayilmaz, nedeniyle birlikte "no_patch" olarak doner; backend kaydeder ve
kullanici yeniden isteyebilir.
"""
import logging
from dataclasses import dataclass

from pydantic import ValidationError

from app.models import ContextFile, Edit, NewFile

logger = logging.getLogger(__name__)

MAX_EDITS = 20
MAX_NEW_FILES = 1
_MAX_TEXT_LENGTH = 2000

NO_PATCH_REASON = "The model did not suggest a patch."
UNUSABLE_REASON = "The suggested patch did not match the current code, so it was discarded. Try again."


@dataclass(frozen=True)
class CheckedPatch:
    status: str
    reason: str | None
    edits: list[Edit]
    new_files: list[NewFile]
    explanation: str


def check_patch(raw: dict, files: list[ContextFile]) -> CheckedPatch:
    explanation = _text(raw.get("explanation"))
    if raw.get("status") != "ok":
        reason = _text(raw.get("reason")) or NO_PATCH_REASON
        return CheckedPatch("no_patch", reason, [], [], explanation or reason)

    problem = _problem(raw, files)
    if problem:
        # Yalnizca nedenin adi; kod icerigi loga yazilmaz.
        logger.warning("Yama reddedildi: %s", problem)
        return CheckedPatch("no_patch", UNUSABLE_REASON, [], [], UNUSABLE_REASON)

    # Donen edit'ler dosyanin kendi satir sonlarini kullanir; backend onlari oldugu gibi uygular.
    originals = {file.path: file.content for file in files}
    edits = []
    for item in raw["edits"]:
        edit = Edit.model_validate(item)
        search, replace = _same_line_endings(edit.search, edit.replace, originals[edit.path])
        edits.append(edit.model_copy(update={"search": search, "replace": replace}))
    new_files = [NewFile.model_validate(item) for item in raw.get("new_files") or []]
    return CheckedPatch("ok", None, edits, new_files, explanation or "Suggested fix for this finding.")


def _problem(raw: dict, files: list[ContextFile]) -> str | None:
    """Yama kullanilamiyorsa nedeni, kullanilabiliyorsa None."""
    raw_edits = raw.get("edits")
    raw_new_files = raw.get("new_files") or []
    if not isinstance(raw_edits, list) or not raw_edits:
        return "edit_yok"
    if not isinstance(raw_new_files, list):
        return "sema"
    if len(raw_edits) > MAX_EDITS:
        return "cok_edit"
    if len(raw_new_files) > MAX_NEW_FILES:
        return "cok_dosya"

    contents = {file.path: file.content for file in files}
    for item in raw_edits:
        try:
            edit = Edit.model_validate(item)
        except ValidationError:
            return "sema"
        if edit.path not in contents:
            return "bilinmeyen_dosya"
        if edit.search == edit.replace:
            return "degisiklik_yok"
        current = contents[edit.path]
        search, replace = _same_line_endings(edit.search, edit.replace, current)
        count = current.count(search)
        if count == 0:
            return "eslesme_yok"
        if count > 1:
            return "birden_cok_eslesme"
        # Ayni dosyadaki sonraki edit bu degisiklikten sonraki metne uygulanir; cakisan edit eslesmez.
        contents[edit.path] = current.replace(search, replace, 1)

    for item in raw_new_files:
        try:
            new_file = NewFile.model_validate(item)
        except ValidationError:
            return "yeni_dosya"
        if new_file.path in contents:
            return "yeni_dosya_var"
    return None


def _same_line_endings(search: str, replace: str, content: str) -> tuple[str, str]:
    """Dosya CRLF kullaniyorsa modelin LF ile yazdigi blok ona cevrilir."""
    if "\r\n" in content and "\r\n" not in search:
        return search.replace("\n", "\r\n"), replace.replace("\n", "\r\n")
    return search, replace


def _text(value) -> str:
    return value.strip()[:_MAX_TEXT_LENGTH] if isinstance(value, str) else ""
