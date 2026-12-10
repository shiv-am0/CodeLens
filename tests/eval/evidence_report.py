"""Report which passages each analysis section would send to the model, and score them.

Free and offline: this runs CodeLens's own evidence selection (`context.request`)
on a snapshot and never calls a provider. Run it before and after a selection
change and compare the two scores.

    python tests/eval/evidence_report.py                            # capture this checkout
    python tests/eval/evidence_report.py --suite all                # this repo + Go, Java, Rust fixtures
    python tests/eval/evidence_report.py --suite go                 # one suite, with per-passage detail
    python tests/eval/evidence_report.py --repo PATH --no-cases     # any local directory
    python tests/eval/evidence_report.py --home DIR --session SID   # existing store, read-only

Two numbers summarize a run:
- expectations met: hand-written "this section should see this code" checks
  from a cases file (by default, the ones for this repository);
- noise passages: passages that waste a slot (lock files, test files outside
  `suggestions`, CodeLens's own prompt text, passages that are mostly imports).
"""

import argparse
import json
import re
import sqlite3
import sys
import tempfile
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from codelens.application import Browser
from codelens.context import SECTIONS, request
from codelens.domain import Evidence, Locations
from codelens.persistence import session

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = Path(__file__).with_name("codelens_cases.json")
FIXTURES = Path(__file__).with_name("fixtures")
# Each suite is a repository and the expectations written for it.
SUITES = {
    "codelens": (ROOT, DEFAULT_CASES),
    "go": (FIXTURES / "go", Path(__file__).with_name("go_cases.json")),
    "java": (FIXTURES / "java", Path(__file__).with_name("java_cases.json")),
    "rust": (FIXTURES / "rust", Path(__file__).with_name("rust_cases.json")),
}
# These path and import rules are kept separate from codelens.context on purpose,
# so a classification bug there cannot hide itself from this yardstick.
LOCK_FILES = {"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "go.sum", "gradle.lockfile"}
TEST_DIRS = {"tests", "test", "__tests__", "spec"}
TEST_CLASS = re.compile(r"[A-Z]\w*(Test|Tests|Spec)\.(java|kt|scala|cs)$")
# Python, JS/TS, Java/Kotlin (package/import), Go, Rust (use/mod), C/C++, C#.
IMPORT = re.compile(
    r"\s*(from\s+\S+\s+import\b|import\b|package\s+[\w.]+\s*;?\s*$|use\s+[\w:{]|mod\s+\w+\s*;"
    r"|#include\b|using\s+[\w.]+\s*;|const\s+\w+\s*=\s*require\()"
)
# Strings CodeLens itself sends as instructions. Finding them in a passage means
# the model is being shown its own prompt instead of the repository's code.
PROMPT_TEXT = [text for pair in SECTIONS.values() for text in pair]


def is_lock(path: str) -> bool:
    name = path.rpartition("/")[2]
    return name in LOCK_FILES or name.endswith((".lock", ".min.js", ".min.css"))


def is_test(path: str) -> bool:
    *folders, name = path.split("/")
    return (
        any(folder in TEST_DIRS or folder.endswith(".Tests") for folder in folders)
        or TEST_CLASS.match(name)
        or name.startswith("test_")
        or name.endswith(("_test.py", "_test.go"))
        or ".test." in name
        or ".spec." in name
        or name == "conftest.py"
    )


def is_doc(path: str) -> bool:
    name = path.rpartition("/")[2].lower()
    return name.endswith((".md", ".rst", ".txt")) and not name.startswith("readme")


def import_share(text: str) -> float:
    """Fraction of non-blank lines that belong to import statements.

    An import line ending in "(" or "{" opens a multi-line import (Python's
    `from x import (`, Go's `import (`, Rust's `use x::{`); the lines up to the
    closing bracket count as imports too.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return 0.0
    count, closer = 0, ""
    for line in lines:
        stripped = line.strip()
        if closer:
            count += 1
            closer = "" if closer in stripped else closer
        elif IMPORT.match(line):
            count += 1
            if stripped.endswith(("(", "{")):
                closer = ")" if stripped.endswith("(") else "}"
    return count / len(lines)


def flags(item: Evidence) -> list[str]:
    """Labels describing what kind of passage this is. Only some of them count as noise."""
    checks = {
        "lock": is_lock(item["path"]),
        "test": is_test(item["path"]),
        "doc": is_doc(item["path"]),
        "prompt": any(text in item["text"] for text in PROMPT_TEXT),
        "imports": import_share(item["text"]) >= 0.5,
    }
    return [name for name, hit in checks.items() if hit]


def is_noise(section: str, labels: list[str]) -> bool:
    # Tests are fair evidence for improvement suggestions; docs are reported but never noise.
    noisy = {"lock", "prompt", "imports"} | ({"test"} if section != "suggestions" else set())
    return bool(noisy & set(labels))


def met(expectation: dict[str, str], evidence: list[Evidence]) -> bool:
    return any(
        fnmatch(item["path"], expectation["path"]) and expectation.get("contains", "") in item["text"]
        for item in evidence
    )


def useful(section: str, evidence: list[Evidence]) -> list[Evidence]:
    """Passages that may meet an expectation.

    Misleading passages cannot: a keyword list that happens to live in the expected
    file must not count as the model seeing that code. A passage heavy with imports
    still counts as noise, but when it contains the expected code, the model sees it.
    """
    return [item for item in evidence if not is_noise(section, [f for f in flags(item) if f != "imports"])]


def report(db: sqlite3.Connection, snapshot: str, budget: int, cases: dict[str, Any]) -> dict[str, Any]:
    """Score every analysis section, then every chat question in the cases file.

    A chat question is scored like a section under the key "chat N"; its case is
    {"question": ..., "expect": [expectations]}.
    """
    runs = [(section, section, None, cases.get("sections", {}).get(section, [])) for section in SECTIONS]
    runs += [
        (f"chat {n}", "chat", case["question"], case["expect"])
        for n, case in enumerate(cases.get("chat", []), start=1)
    ]
    sections: dict[str, Any] = {}
    for key, section, question, wanted in runs:
        _, evidence = request(db, snapshot, section, question, [], budget)
        passages = [
            {
                "label": item["label"],
                "path": item["path"],
                "start": item["start"],
                "end": item["end"],
                "flags": flags(item),
            }
            for item in evidence
        ]
        expectations = [
            {**expectation, "met": met(expectation, useful(section, evidence))} for expectation in wanted
        ]
        sections[key] = {
            "question": question,
            "passages": passages,
            "noise": sum(is_noise(section, p["flags"]) for p in passages),
            "expectations": expectations,
        }
    every = [e for s in sections.values() for e in s["expectations"]]
    return {
        "sections": sections,
        "expectations_met": sum(e["met"] for e in every),
        "expectations_total": len(every),
        "noise": sum(s["noise"] for s in sections.values()),
        "passages": sum(len(s["passages"]) for s in sections.values()),
    }


def show(result: dict[str, Any]) -> None:
    for name, section in result["sections"].items():
        expectations = section["expectations"]
        hits = sum(e["met"] for e in expectations)
        asked = f" ({section['question']})" if section.get("question") else ""
        print(
            f"== {name}{asked}: {len(section['passages'])} passages, {section['noise']} noise, "
            f"expectations {hits}/{len(expectations)}"
        )
        for p in section["passages"]:
            marker = "x" if is_noise(name, p["flags"]) else " "
            labels = f"  [{', '.join(p['flags'])}]" if p["flags"] else ""
            print(f"  {marker} {p['label']:<4} {p['path']}:L{p['start']}-L{p['end']}{labels}")
        for e in expectations:
            contains = f' containing "{e["contains"]}"' if e.get("contains") else ""
            print(f"  {'✓' if e['met'] else '✗'} expect {e['path']}{contains}: {e['why']}")
        print()
    print(
        f"Expectations met: {result['expectations_met']}/{result['expectations_total']}   "
        f"Noise passages: {result['noise']}/{result['passages']}   (x = noise)"
    )


def read_only(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def run(
    repo: Path | None, home: Path | None, sid: str | None, budget: int, cases: dict[str, Any]
) -> dict[str, Any]:
    """Score one snapshot: a fresh capture of `repo`, or session `sid` in an existing store."""
    with tempfile.TemporaryDirectory() as tmp:
        if home:
            store = home / "data" / "codelens.sqlite3"
        else:
            temp = Path(tmp)
            locations = Locations(temp / "data", temp / "config", temp / "cache")
            sid = Browser(offline=True, locations=locations).open(str(repo))["session_id"]
            store = locations.data / "codelens.sqlite3"
        db = read_only(store)
        try:
            return report(db, session(db, sid)["snapshot_id"], budget, cases)
        finally:
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--suite", choices=[*SUITES, "all"], help="a built-in repository and its cases")
    parser.add_argument("--repo", type=Path, help="local directory to capture (default: this repo)")
    parser.add_argument("--home", type=Path, help="existing CODELENS_HOME to read instead of capturing")
    parser.add_argument("--session", help="session ID inside --home")
    parser.add_argument("--input-bytes", type=int, default=12000, help="evidence budget, as in settings")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="expectations file")
    parser.add_argument("--no-cases", action="store_true", help="report passages and noise only")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()
    if bool(args.home) != bool(args.session):
        parser.error("--home and --session go together.")
    if args.suite and (args.repo or args.home):
        parser.error("--suite cannot be combined with --repo or --home.")

    if args.suite == "all":
        results = {
            name: run(repo, None, None, args.input_bytes, json.loads(cases.read_text()))
            for name, (repo, cases) in SUITES.items()
        }
        if args.json:
            json.dump(results, sys.stdout, indent=2)
            print()
        else:
            summary(results)
        return
    repo, cases_file = SUITES[args.suite] if args.suite else (args.repo or ROOT, args.cases)
    cases = {} if args.no_cases else json.loads(cases_file.read_text())
    result = run(repo, args.home, args.session, args.input_bytes, cases)
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
    else:
        show(result)


def summary(results: dict[str, dict[str, Any]]) -> None:
    """One line per suite and section, then the totals."""
    names = [*SECTIONS, "chat"]
    print(f"{'suite':<10}" + "".join(f"{n[:8]:>10}" for n in names) + f"{'met':>8}{'noise':>9}")
    for suite, result in results.items():
        cells = []
        for n in names:
            # The chat column adds up every "chat N" question.
            expectations = [
                e
                for key, s in result["sections"].items()
                if key == n or key.startswith(f"{n} ")
                for e in s["expectations"]
            ]
            cells.append(f"{sum(e['met'] for e in expectations)}/{len(expectations)}")
        met = f"{result['expectations_met']}/{result['expectations_total']}"
        print(
            f"{suite:<10}"
            + "".join(f"{c:>10}" for c in cells)
            + f"{met:>8}{result['noise']:>5}/{result['passages']}"
        )
    met = sum(r["expectations_met"] for r in results.values())
    total = sum(r["expectations_total"] for r in results.values())
    noise = sum(r["noise"] for r in results.values())
    passages = sum(r["passages"] for r in results.values())
    print(f"Total: expectations met {met}/{total}, noise passages {noise}/{passages}")


if __name__ == "__main__":
    main()
