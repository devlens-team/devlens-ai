"""Kontrat testleri: örnekler şemaya uyuyor mu, bozuk veriler reddediliyor mu?

Çalıştırma (contracts/ klasöründe):
    pip install -r requirements.txt
    pytest
"""
import copy
import json
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "devlens.schema.json").read_text(encoding="utf-8"))
EXAMPLES = ROOT / "examples"

# örnek dosya adı -> şemadaki tip adı
EXAMPLE_TYPES = {
    "finding": "Finding",
    "analyze-request": "AnalyzeRequest",
    "analyze-response": "AnalyzeResponse",
    "patch-request": "PatchRequest",
    "patch-response": "Patch",
    "patch-no-patch": "Patch",
    "error": "Error",
}


def load(name):
    return copy.deepcopy(json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8")))


def validate(instance, type_name):
    wrapper = {"$ref": f"#/$defs/{type_name}", "$defs": SCHEMA["$defs"]}
    jsonschema.validate(instance, wrapper)


def assert_invalid(instance, type_name):
    with pytest.raises(jsonschema.ValidationError):
        validate(instance, type_name)


@pytest.mark.parametrize("name,type_name", list(EXAMPLE_TYPES.items()))
def test_example_is_valid(name, type_name):
    validate(load(name), type_name)


def test_all_examples_are_covered():
    on_disk = {p.stem for p in EXAMPLES.glob("*.json")}
    assert on_disk == set(EXAMPLE_TYPES)


def test_example_lines_are_consistent():
    # Şema satır sırasını denetleyemez; kuralı burada belgeliyoruz.
    for name in ("finding", "analyze-response"):
        data = load(name)
        findings = data["findings"] if "findings" in data else [data]
        for f in findings:
            assert f["line_start"] <= f["line_end"]


def test_finding_rejects_unknown_severity():
    f = load("finding")
    f["severity"] = "urgent"
    assert_invalid(f, "Finding")


def test_finding_rejects_zero_line():
    f = load("finding")
    f["line_start"] = 0
    assert_invalid(f, "Finding")


def test_finding_rejects_confidence_above_one():
    f = load("finding")
    f["confidence"] = 1.5
    assert_invalid(f, "Finding")


def test_finding_rejects_extra_field():
    f = load("finding")
    f["fix"] = "extra"
    assert_invalid(f, "Finding")


def test_finding_rejects_empty_evidence():
    f = load("finding")
    f["evidence"] = ""
    assert_invalid(f, "Finding")


@pytest.mark.parametrize("bad_path", ["../etc/passwd", "/etc/passwd", "a/../b.py"])
def test_paths_reject_traversal(bad_path):
    f = load("finding")
    f["file"] = bad_path
    assert_invalid(f, "Finding")


def test_path_with_double_dot_in_name_is_allowed():
    f = load("finding")
    f["file"] = "docs/notes..txt"
    validate(f, "Finding")


def test_analyze_request_needs_files():
    r = load("analyze-request")
    r["files"] = []
    assert_invalid(r, "AnalyzeRequest")


def test_analyze_request_rejects_bad_sha():
    r = load("analyze-request")
    r["head_sha"] = "not-a-sha"
    assert_invalid(r, "AnalyzeRequest")


def test_analyze_request_rejects_unknown_provider():
    r = load("analyze-request")
    r["provider"] = "openai"
    assert_invalid(r, "AnalyzeRequest")


def test_patch_ok_requires_edits():
    p = load("patch-response")
    p["edits"] = []
    assert_invalid(p, "Patch")


def test_patch_no_patch_must_have_no_edits():
    p = load("patch-no-patch")
    p["edits"] = [{"path": "app/db.py", "search": "a", "replace": "b"}]
    assert_invalid(p, "Patch")


def test_patch_new_files_only_under_tests():
    p = load("patch-response")
    p["new_files"][0]["path"] = "app/evil.py"
    assert_invalid(p, "Patch")


def test_patch_new_files_reject_traversal():
    p = load("patch-response")
    p["new_files"][0]["path"] = "tests/../app/evil.py"
    assert_invalid(p, "Patch")


def test_error_requires_retryable_flag():
    e = load("error")
    del e["error"]["retryable"]
    assert_invalid(e, "Error")
