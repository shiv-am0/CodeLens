"""The evidence report is the yardstick for selection changes, so its own rules are tested."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from codelens.context import SECTIONS
from codelens.domain import Evidence

SCRIPT = Path(__file__).resolve().parents[1] / "eval" / "evidence_report.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("evidence_report", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report = load()


def passage(path: str, text: str = "x = 1\n") -> Evidence:
    return {"label": "E1", "path": path, "start": 1, "end": 1, "chunk_id": 1, "text": text}


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("frontend/package-lock.json", ["lock"]),
        ("vendor/app.min.js", ["lock"]),
        ("tests/unit/test_api.py", ["test"]),
        ("backend/conftest.py", ["test"]),
        ("web/src/api.spec.ts", ["test"]),
        ("docs/PLAN.md", ["doc"]),
        ("README.md", []),
        ("src/app/routes.py", []),
    ],
)
def test_path_flags(path: str, expected: list[str]) -> None:
    assert report.flags(passage(path)) == expected


def test_multi_line_imports_count_as_imports() -> None:
    text = "from a import (\n    b,\n    c,\n)\nimport os\n\nrouter = APIRouter()\n"
    assert report.import_share(text) == 5 / 6
    assert "imports" in report.flags(passage("routes.py", text))
    assert "imports" not in report.flags(passage("routes.py", "import os\n@router.get('/a')\ndef a(): ...\n"))


def test_codelens_prompt_text_is_flagged() -> None:
    assert report.flags(passage("context.py", '"api": ("x", "route router endpoint schema serializer')) == []
    assert report.flags(passage("context.py", f'("Document...", "{SECTIONS["api"][1]}")')) == ["prompt"]


def test_tests_are_noise_except_for_suggestions() -> None:
    assert report.is_noise("api", ["test"]) and not report.is_noise("suggestions", ["test"])
    assert report.is_noise("suggestions", ["lock"]) and not report.is_noise("overview", ["doc"])


def test_expectation_needs_matching_path_and_text() -> None:
    evidence = [passage("backend/app/api/routes.py", "@router.get('/a')\n")]
    assert report.met({"path": "backend/*/routes.py", "contains": "@router."}, evidence)
    assert not report.met({"path": "backend/*/routes.py", "contains": "@app.command"}, evidence)
    assert not report.met({"path": "src/*", "contains": ""}, evidence)


def test_end_to_end_report_on_a_small_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "routes.py").write_text(
        "from fastapi import APIRouter\n\n@router.get('/items')\ndef items(): ...\n"
    )
    (repo / "tests" / "test_routes.py").write_text("@router.get('/fake')\n")
    (repo / "package-lock.json").write_text('{"route": "router endpoint"}\n')
    cases = tmp_path / "cases.json"
    # The second expectation is only met by the test file, which is noise for api, so it fails.
    api_cases = [
        {"path": "routes.py", "contains": "@router.get"},
        {"path": "tests/*", "contains": "@router.get"},
    ]
    cases.write_text(json.dumps({"sections": {"api": api_cases}}))
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), "--cases", str(cases), "--json"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    result = json.loads(run.stdout)
    api = result["sections"]["api"]
    flagged = {p["path"]: p["flags"] for p in api["passages"]}
    # Selection offers api neither lock files nor tests, so the second expectation cannot be met.
    assert "package-lock.json" not in flagged and "tests/test_routes.py" not in flagged
    assert api["noise"] == 0 and [e["met"] for e in api["expectations"]] == [True, False]
    assert (result["expectations_met"], result["expectations_total"]) == (1, 2)
    assert result["passages"] == sum(len(s["passages"]) for s in result["sections"].values())


@pytest.mark.parametrize(
    ("text", "share"),
    [
        ('package main\n\nimport (\n\t"fmt"\n\t"os"\n)\n\nfunc main() {}\n', 5 / 6),
        ("use std::io;\nuse axum::{\n    Router,\n};\n\nfn main() {}\n", 4 / 5),
        ("package shop;\nimport java.util.List;\npublic class Cart {}\n", 2 / 3),
    ],
)
def test_import_share_understands_go_rust_and_java(text: str, share: float) -> None:
    assert report.import_share(text) == share


def test_import_heavy_passages_count_for_expectations_but_misleading_ones_do_not() -> None:
    main_go = passage("main.go", 'import (\n\t"a"\n\t"b"\n\t"c"\n)\nfunc main() {}\n')
    fixture = passage("internal/api/routes_test.go", 'r.GET("/widgets", h)\n')
    keyword_list = passage("context.py", f'("Document...", "{SECTIONS["api"][1]}")')
    assert report.flags(main_go) == ["imports"]
    assert report.useful("api", [main_go, fixture, keyword_list]) == [main_go]
