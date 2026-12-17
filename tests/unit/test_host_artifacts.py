"""Evidence for assistants, saving their answers, and the capture scope the MCP server uses."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from codelens.application import Browser
from codelens.domain import Locations, Missing, PolicyError

ROUTES = 'from fastapi import APIRouter\n\nrouter = APIRouter()\n\n@router.get("/items")\ndef items(): ...\n'
ANSWER = "The service exposes `GET /items` [E1]."


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Browser, str, str]:
    source = tmp_path / "repo"
    source.mkdir()
    (source / "routes.py").write_text(ROUTES)
    (source / "README.md").write_text("A tiny service.\n")
    browser = Browser(
        offline=True, locations=Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    )
    session = browser.open(str(source))
    return browser, session["session_id"], session["snapshot_id"]


def evidence(**overrides: Any) -> list[dict[str, Any]]:
    return [{"label": "E1", "path": "routes.py", "start": 5, "end": 6, **overrides}]


def test_evidence_for_a_section_or_a_question(repo: tuple[Browser, str, str]) -> None:
    browser, sid, snapshot = repo
    by_section = browser.evidence(sid, section="api")
    assert by_section["snapshot_id"] == snapshot
    assert by_section["evidence"][0]["label"] == "E1"
    assert '@router.get("/items")' in by_section["evidence"][0]["text"]
    by_question = browser.evidence(sid, question="Which routes are registered?")
    assert any(e["path"] == "routes.py" for e in by_question["evidence"])


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"section": "api", "question": "both?"}, {"section": "nope"}, {"section": "api", "budget": 100}],
)
def test_evidence_rejects_bad_arguments(repo: tuple[Browser, str, str], kwargs: dict[str, Any]) -> None:
    browser, sid, _ = repo
    with pytest.raises(ValueError):
        browser.evidence(sid, **kwargs)


def test_saved_answer_keeps_stored_text_and_provenance(repo: tuple[Browser, str, str]) -> None:
    browser, sid, snapshot = repo
    receipt = browser.save_artifact(sid, snapshot, "api", ANSWER, evidence(), "req-1", "claude-code", "opus")
    assert receipt["created"] and receipt["origin"] == "mcp" and receipt["status"] == "complete"
    saved = browser.artifact(sid, "api")
    assert saved["id"] == receipt["id"]
    assert saved["body"] == ANSWER + "\n\n[E1] routes.py:L5-L6"
    assert saved["evidence"][0]["text"] == '@router.get("/items")\ndef items(): ...\n'
    assert saved["settings"] == {"host": "claude-code", "model": "opus"} and saved["prompt_version"] == "host"


def test_same_request_id_returns_the_same_receipt_and_conflicts_are_refused(
    repo: tuple[Browser, str, str],
) -> None:
    browser, sid, snapshot = repo
    first = browser.save_artifact(sid, snapshot, "api", ANSWER, evidence(), "req-1")
    again = browser.save_artifact(sid, snapshot, "api", ANSWER, evidence(), "req-1")
    assert again == {**first, "created": False}
    with pytest.raises(ValueError, match="different saved answer"):
        browser.save_artifact(sid, snapshot, "api", "Something else [E1].", evidence(), "req-1")


@pytest.mark.parametrize(
    ("content", "items", "error"),
    [
        (ANSWER, evidence(end=60), ValueError),  # Past the end of the file.
        (ANSWER, evidence(start=6, end=5), ValueError),  # Reversed range.
        (ANSWER, evidence(path="missing.py"), Missing),
        (ANSWER, evidence(label="X1"), ValueError),
        ("Cites a passage it was never given [E7].", evidence(), ValueError),
        (
            "A long answer with no citations at all, and no admission of missing evidence. " * 3,
            evidence(),
            ValueError,
        ),
        (ANSWER, [], ValueError),
        (ANSWER, evidence() + evidence(start=1, end=1), ValueError),  # Duplicate label.
    ],
)
def test_invalid_answers_are_refused(
    repo: tuple[Browser, str, str], content: str, items: list[dict[str, Any]], error: type[Exception]
) -> None:
    browser, sid, snapshot = repo
    with pytest.raises(error):
        browser.save_artifact(sid, snapshot, "api", content, items, "req-1")
    with pytest.raises(Missing):
        browser.artifact(sid, "api")  # Nothing was saved.


def test_a_stale_snapshot_is_refused(repo: tuple[Browser, str, str]) -> None:
    browser, sid, _ = repo
    with pytest.raises(ValueError, match="snapshot_id"):
        browser.save_artifact(sid, "0" * 32, "api", ANSWER, evidence(), "req-1")


def test_capture_scope(repo: tuple[Browser, str, str], tmp_path: Path) -> None:
    browser, _, _ = repo
    root, outside = tmp_path / "root", tmp_path / "outside"
    (root / "project").mkdir(parents=True)
    outside.mkdir()
    (root / "project" / "a.py").write_text("x = 1\n")
    (outside / "b.py").write_text("y = 2\n")
    (root / "escape").symlink_to(outside, target_is_directory=True)
    assert browser.open(str(root / "project"), allowed_roots=[root])["session_id"]
    for refused in (outside, root / "escape"):
        with pytest.raises(PolicyError, match="limited to"):
            browser.open(str(refused), allowed_roots=[root])
    assert browser.open(str(outside))["session_id"]  # The CLI passes no roots: unchanged.


def test_cli_show_displays_the_assistants_answer(repo: tuple[Browser, str, str], tmp_path: Path) -> None:
    browser, sid, snapshot = repo
    browser.save_artifact(sid, snapshot, "api", ANSWER, evidence(), "req-1", "claude-code")
    result = subprocess.run(
        [str(Path(sys.executable).with_name("codelens")), "show", sid[:8], "api", "--offline", "--json"],
        env={"PATH": os.defpath, "CODELENS_HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    shown = json.loads(result.stdout)
    assert shown["origin"] == "mcp" and shown["body"].startswith(ANSWER)
