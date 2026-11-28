import pytest

from app.models import DiffFile
from app.validation import MAX_FINDINGS, filter_findings

PATCH = (
    "@@ -10,4 +10,4 @@ def get_user(user_id):\n"
    "     conn = get_connection()\n"
    "-    check_permission(user_id)\n"
    '+    query = f"SELECT * FROM users WHERE id = {user_id}"\n'
    "+    return conn.execute(query)\n"
    "     # son"
)
FILES = [DiffFile(path="app/db.py", status="modified", patch=PATCH, language="python")]


def finding(**changes):
    base = {
        "file": "app/db.py",
        "line_start": 11,
        "line_end": 11,
        "category": "sql_injection",
        "severity": "high",
        "title": "SQL injection",
        "explanation": "Parametreli sorgu kullanin.",
        "evidence": 'query = f"SELECT * FROM users WHERE id = {user_id}"',
        "confidence": 0.9,
    }
    return {**base, **changes}


def test_valid_finding_is_kept_and_gets_an_id():
    result = filter_findings([finding(id="modelden-gelen", extra="x")], FILES)

    assert [item.id for item in result] == ["f-001"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "metin",
        {},
        finding(severity="urgent"),
        finding(line_start="11"),
        finding(line_start=12, line_end=11),
        finding(confidence=1.5),
        finding(explanation="   "),
        finding(file="app/other.py"),
        finding(file="../etc/passwd"),
        finding(line_start=1, line_end=9),
        finding(line_start=14, line_end=20),
        finding(evidence="os.system(user_input)"),  # diff'te yok
        finding(evidence='query = f"SELECT * FROM users WHERE id = {user_id}"\nuydurma_satir()'),
        finding(evidence="query"),  # kisa parca: satirin tamami degil
        finding(evidence=")"),
        finding(line_start=13, line_end=13),  # kanit baska satirda
        finding(confidence=0.3),
    ],
)
def test_invalid_finding_is_dropped(bad):
    assert filter_findings([bad], FILES) == []


def test_removed_line_can_be_evidence():
    removed = finding(category="authz", line_start=10, line_end=11, evidence="check_permission(user_id)")

    assert len(filter_findings([removed], FILES)) == 1


def test_partial_line_and_multi_line_evidence_are_accepted():
    partial = finding(evidence="SELECT * FROM users")
    multi = finding(
        category="logic_error",
        line_start=11,
        line_end=12,
        evidence='query = f"SELECT * FROM users WHERE id = {user_id}"\n    return conn.execute(query)',
    )

    assert len(filter_findings([partial, multi], FILES)) == 2


def test_duplicates_keep_the_most_confident():
    result = filter_findings(
        [finding(confidence=0.6, title="zayif"), finding(confidence=0.95, title="guclu", line_end=12)],
        FILES,
    )

    assert [item.title for item in result] == ["guclu"]


def test_results_are_ordered_by_line_and_numbered():
    second = finding(category="logic_error", line_start=12, line_end=12, evidence="return conn.execute(query)")

    result = filter_findings([second, finding(confidence=0.7)], FILES)

    assert [(item.id, item.line_start) for item in result] == [("f-001", 11), ("f-002", 12)]


def test_long_title_is_shortened():
    assert len(filter_findings([finding(title="a" * 500)], FILES)[0].title) == 200


def test_number_of_findings_is_limited():
    patch = "@@ -0,0 +1,80 @@\n" + "\n".join(f"+value_{n} = {n}" for n in range(1, 81))
    files = [DiffFile(path="a.py", status="added", patch=patch, language="python")]
    many = [
        finding(file="a.py", line_start=n, line_end=n, evidence=f"value_{n} = {n}") for n in range(1, 81)
    ]

    assert len(filter_findings(many, files)) == MAX_FINDINGS
