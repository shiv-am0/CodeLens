"""Citation validation applied before any generated answer is accepted."""

import pytest

from codelens.context import encode, finish, signature
from codelens.domain import Evidence, GenerationError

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
