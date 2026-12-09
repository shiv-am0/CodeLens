"""Evidence selection and the citation validation applied before any answer is accepted."""

from pathlib import Path

import pytest

from codelens import persistence
from codelens.application import Browser
from codelens.context import encode, finish, kind, request, signature
from codelens.domain import Evidence, GenerationError, Locations

# Dense with the api section's keywords, so it would outrank real code without demotion.
KEYWORDS = "route router endpoint schema\n" * 3


def evidence_paths(tmp_path: Path, files: dict[str, str], section: str) -> list[str]:
    """Capture `files` as a local repository and return the paths `section` would cite, in order."""
    repo = tmp_path / "repo"
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    sid = Browser(offline=True, locations=locations).open(str(repo))["session_id"]
    with persistence.connect(locations) as db:
        snapshot = persistence.session(db, sid)["snapshot_id"]
        _, evidence = request(db, snapshot, section, None, [], 12000)
    return [item["path"] for item in evidence]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("frontend/package-lock.json", "generated"),
        ("Cargo.lock", "generated"),
        ("static/app.min.js", "generated"),
        ("tests/unit/test_api.py", "test"),
        ("pkg/handler_test.go", "test"),
        ("web/src/api.spec.ts", "test"),
        ("backend/conftest.py", "test"),
        ("docs/PLAN.md", "doc"),
        ("notes.txt", "doc"),
        ("README.md", "code"),
        ("backend/requirements.txt", "code"),
        ("src/app/routes.py", "code"),
    ],
)
def test_kind_classifies_paths(path: str, expected: str) -> None:
    assert kind(path) == expected


def test_code_outranks_denser_tests_and_docs_and_lock_files_are_never_evidence(tmp_path: Path) -> None:
    files = {
        "routes.py": '@router.get("/items")\ndef items(): ...\n',
        "tests/test_routes.py": KEYWORDS,
        "docs/NOTES.md": KEYWORDS,
        "package-lock.json": KEYWORDS * 5,
        "unrelated.py": "x = 1\n",
    }
    # Demoted files keep their score order among themselves; files matching nothing come last.
    assert evidence_paths(tmp_path, files, "api") == [
        "routes.py",
        "tests/test_routes.py",
        "docs/NOTES.md",
        "unrelated.py",
    ]


def test_suggestions_rank_tests_as_code(tmp_path: Path) -> None:
    files = {
        "app.py": "def run(): raise ValueError('error')\n",
        "tests/test_app.py": "def test_error(): ...  # retry timeout validation exception error\n",
    }
    assert evidence_paths(tmp_path, files, "suggestions") == ["tests/test_app.py", "app.py"]


EVIDENCE: list[Evidence] = [
    {"label": "E1", "path": "app.py", "start": 3, "end": 9, "chunk_id": 1, "text": "..."},
    {"label": "E2", "path": "db.py", "start": 1, "end": 4, "chunk_id": 2, "text": "..."},
]


def test_cited_answer_gets_reference_lines_for_cited_labels_only() -> None:
    result = finish("Routes live in app.py [E1].", "overview", EVIDENCE)
    assert result == "Routes live in app.py [E1].\n\n[E1] app.py:L3-L9"


@pytest.mark.parametrize(
    "text",
    ["", "   ", "No citations at all.", "Cites a passage that was never supplied [E7]."],
)
def test_rejects_missing_or_unknown_citations(text: str) -> None:
    with pytest.raises(GenerationError):
        finish(text, "overview", EVIDENCE)


def test_explicit_insufficient_evidence_is_accepted_without_citations() -> None:
    text = "There is Insufficient Evidence to describe the database."
    assert finish(text, "database", EVIDENCE) == text


def test_diagram_references_are_mermaid_comments() -> None:
    text = "flowchart TD\n  A --> B\n%% [E2]"
    assert finish(text, "diagram", EVIDENCE).endswith("\n\n%% [E2] db.py:L1-L4")


@pytest.mark.parametrize(
    "text",
    ["```mermaid\nflowchart TD\n  A --> B\n```\n%% [E1]", "sequenceDiagram\n  A->>B: hi\n%% [E1]"],
)
def test_diagram_must_be_a_raw_flowchart(text: str) -> None:
    with pytest.raises(GenerationError):
        finish(text, "diagram", EVIDENCE)


def test_signature_ignores_key_order() -> None:
    assert encode({"b": 1, "a": "é"}) == '{"a":"é","b":1}'
    assert signature({"a": 1, "b": 2}) == signature({"b": 2, "a": 1})
