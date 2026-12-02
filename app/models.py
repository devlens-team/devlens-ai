"""Kontrat modelleri. Tek kaynak contracts/devlens.schema.json; burada o semanin karsiligi durur."""
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

_REPO_PATH = re.compile(r"(?!/)(?!(?:.*/)?\.\.(?:/|$)).+")


def _check_repo_path(value: str) -> str:
    if not _REPO_PATH.fullmatch(value):
        raise ValueError("yol repo kokune gore olmali, '/' ile baslayamaz ve '..' iceremez")
    return value


RepoPath = Annotated[str, Field(min_length=1, max_length=1024), AfterValidator(_check_repo_path)]
Sha = Annotated[str, Field(pattern=r"^[0-9a-f]{7,64}$")]
PromptVersion = Annotated[str, Field(pattern=r"^[a-z_]+_v[0-9]+$")]
# Istege bagli model secimi; servisin izin verdigi modellerden biri olmali (GET /v1/models).
ModelName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9.-]{0,63}$")]
NonEmptyStr = Annotated[str, Field(min_length=1)]
NonNegativeInt = Annotated[int, Field(ge=0)]
LineNumber = Annotated[int, Field(ge=1)]

ProviderName = Literal["gemini", "local"]
Severity = Literal["low", "medium", "high", "critical"]
Category = Literal[
    "sql_injection",
    "command_injection",
    "path_traversal",
    "authz",
    "input_validation",
    "logic_error",
    "other",
]


class ContractModel(BaseModel):
    # strict: "12" gibi degerler sayiya cevrilmez. forbid: kontratta olmayan alan reddedilir.
    model_config = ConfigDict(strict=True, extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _reject_null(cls, data):
        # Kontratta istege bagli alanlar gonderilmeyebilir ama null olamaz.
        if isinstance(data, dict):
            nulls = sorted(str(key) for key, value in data.items() if value is None)
            if nulls:
                raise ValueError(f"null olamaz: {', '.join(nulls)}")
        return data


class DiffFile(ContractModel):
    path: RepoPath
    previous_path: RepoPath | None = None
    status: Literal["added", "modified", "removed", "renamed"]
    patch: str
    language: NonEmptyStr
    truncated: bool | None = None


class ContextFile(ContractModel):
    path: RepoPath
    content: str
    role: Literal["full_file", "related_function", "existing_test"] | None = None


class AnalyzeRequest(ContractModel):
    repo: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")]
    pr_number: Annotated[int, Field(ge=1)]
    head_sha: Sha
    files: Annotated[list[DiffFile], Field(min_length=1, max_length=300)]
    context_files: list[ContextFile] | None = None
    context_level: Literal["diff", "functions", "tests"]
    provider: ProviderName
    prompt_version: PromptVersion
    model: ModelName | None = None


class Finding(ContractModel):
    id: Annotated[str, Field(min_length=1, max_length=64)]
    file: RepoPath
    line_start: LineNumber
    line_end: LineNumber
    category: Category
    severity: Severity
    title: Annotated[str, Field(min_length=1, max_length=200)]
    explanation: NonEmptyStr
    evidence: NonEmptyStr
    confidence: Annotated[float, Field(ge=0, le=1)]

    @model_validator(mode="after")
    def _check_line_order(self):
        if self.line_start > self.line_end:
            raise ValueError("line_start, line_end degerinden buyuk olamaz")
        return self


class SkippedFile(ContractModel):
    path: RepoPath
    reason: Literal["binary", "too_large", "unsupported_language", "generated", "token_limit"]


class Usage(ContractModel):
    input_tokens: NonNegativeInt
    output_tokens: NonNegativeInt
    latency_ms: NonNegativeInt


class AnalyzeResponse(ContractModel):
    head_sha: Sha
    findings: list[Finding]
    skipped_files: list[SkippedFile]
    model: NonEmptyStr
    provider: ProviderName
    prompt_version: PromptVersion
    usage: Usage


class PatchRequest(ContractModel):
    finding: Finding
    head_sha: Sha
    # Yamalanacak dosyalarin PR head'indeki tam icerigi.
    file_contents: Annotated[list[ContextFile], Field(min_length=1, max_length=20)]
    provider: ProviderName
    prompt_version: PromptVersion
    model: ModelName | None = None


class Edit(ContractModel):
    path: RepoPath
    # Dosyada tam bir kez eslesmelidir.
    search: NonEmptyStr
    replace: str


class NewFile(ContractModel):
    # v1'de yalnizca tests/ altinda yeni .py test dosyasi.
    path: Annotated[
        str, Field(pattern=r"^tests?/[A-Za-z0-9_./-]+\.py$"), AfterValidator(_check_repo_path)
    ]
    content: NonEmptyStr


class Patch(ContractModel):
    finding_id: NonEmptyStr
    source_sha: Sha
    status: Literal["ok", "no_patch"]
    reason: str | None = None
    edits: list[Edit]
    new_files: list[NewFile]
    explanation: str
    model: NonEmptyStr
    usage: Usage

    @model_validator(mode="after")
    def _check_status(self):
        if self.status == "ok" and not self.edits:
            raise ValueError("status ok ise en az bir edit olmali")
        if self.status == "no_patch" and (self.edits or self.new_files):
            raise ValueError("status no_patch ise edits ve new_files bos olmali")
        return self


class ModelList(BaseModel):
    """Secilebilecek modeller. fake: servis sahte modda; secim etkisizdir."""

    provider: ProviderName
    default: str
    models: list[str]
    fake: bool
