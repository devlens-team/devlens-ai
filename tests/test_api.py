"""Uc nokta testleri. Yanitlar dogrudan kontrat semasina karsi dogrulanir."""
import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.providers.fake import FakeProvider

CONTRACTS = Path(__file__).resolve().parent.parent / "contracts"
SCHEMA = json.loads((CONTRACTS / "devlens.schema.json").read_text(encoding="utf-8"))

client = TestClient(app, raise_server_exceptions=False)


def validate(instance, type_name):
    jsonschema.validate(instance, {"$ref": f"#/$defs/{type_name}", "$defs": SCHEMA["$defs"]})


def example_request():
    return json.loads((CONTRACTS / "examples" / "analyze-request.json").read_text(encoding="utf-8"))


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    body = response.json()
    validate(body, "Error")
    assert body["error"]["code"] == code


@pytest.fixture(autouse=True)
def fake_mode(monkeypatch):
    monkeypatch.setenv("DEVLENS_FAKE_LLM", "1")
    # Testler gelistiricinin ortamindaki gercek anahtari kullanmasin.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "UP"}


def test_analyze_returns_contract_response():
    request = example_request()
    response = client.post("/v1/analyze", json=request)

    assert response.status_code == 200
    body = response.json()
    validate(body, "AnalyzeResponse")
    assert body["head_sha"] == request["head_sha"]
    assert body["provider"] == "gemini"
    assert body["model"] == "fake"
    finding = body["findings"][0]
    assert (finding["file"], finding["line_start"], finding["line_end"]) == ("app/db.py", 42, 42)


def test_files_without_patch_are_reported_as_skipped():
    request = example_request()
    request["files"] = [
        {"path": "assets/logo.png", "status": "added", "patch": "", "language": "binary"},
        {"path": "data/big.json", "status": "modified", "patch": "", "language": "json", "truncated": True},
        {"path": "app/old.py", "status": "removed", "patch": "", "language": "python"},
    ]
    response = client.post("/v1/analyze", json=request)

    assert response.status_code == 200
    body = response.json()
    validate(body, "AnalyzeResponse")
    assert body["findings"] == []
    assert body["skipped_files"] == [
        {"path": "assets/logo.png", "reason": "binary"},
        {"path": "data/big.json", "reason": "too_large"},
    ]


def _set(key, value):
    return lambda request: request.__setitem__(key, value)


def _set_file(key, value):
    return lambda request: request["files"][0].__setitem__(key, value)


@pytest.mark.parametrize(
    "break_request",
    [
        _set("head_sha", "not-a-sha"),
        _set("pr_number", "12"),
        _set("pr_number", 0),
        _set("provider", "openai"),
        _set("prompt_version", "v1"),
        _set("repo", "sahipsiz"),
        _set("files", []),
        _set("context_files", None),
        _set("github_token", "x"),
        _set_file("path", "/etc/passwd"),
        _set_file("path", "app/../secret.py"),
        _set_file("status", "copied"),
        _set_file("previous_path", None),
        lambda request: request.pop("context_level"),
    ],
)
def test_invalid_request_is_rejected_like_the_schema(break_request):
    request = example_request()
    break_request(request)

    with pytest.raises(jsonschema.ValidationError):
        validate(request, "AnalyzeRequest")
    assert_error(client.post("/v1/analyze", json=request), 422, "invalid_request")


def test_broken_json_is_rejected():
    response = client.post("/v1/analyze", content="{", headers={"Content-Type": "application/json"})
    assert_error(response, 422, "invalid_request")


def test_validation_message_does_not_echo_input():
    request = example_request()
    request["head_sha"] = "GIZLI-DEGER"
    response = client.post("/v1/analyze", json=request)
    assert "GIZLI-DEGER" not in response.text


def test_unknown_route_uses_error_body():
    assert_error(client.get("/yok"), 404, "invalid_request")


@pytest.mark.parametrize("provider,status_code", [("gemini", 503), ("local", 501)])
def test_unavailable_providers(monkeypatch, provider, status_code):
    monkeypatch.delenv("DEVLENS_FAKE_LLM")
    request = example_request()
    request["provider"] = provider
    assert_error(client.post("/v1/analyze", json=request), status_code, "model_error")


def test_files_over_the_size_limit_are_skipped(monkeypatch):
    monkeypatch.setattr("app.main.MAX_DIFF_CHARS", 300)
    request = example_request()
    big = dict(request["files"][0], path="app/big.py", patch="@@ -0,0 +1 @@\n+" + "x" * 400)
    request["files"].insert(0, big)
    response = client.post("/v1/analyze", json=request)

    body = response.json()
    validate(body, "AnalyzeResponse")
    assert body["skipped_files"] == [{"path": "app/big.py", "reason": "token_limit"}]
    assert body["findings"][0]["file"] == "app/db.py"


def test_unexpected_error_does_not_leak_details(monkeypatch):
    def boom(self, request, files):
        raise RuntimeError("ic ayrinti")

    monkeypatch.setattr(FakeProvider, "analyze", boom)
    response = client.post("/v1/analyze", json=example_request())

    assert_error(response, 500, "internal")
    assert "ic ayrinti" not in response.text
