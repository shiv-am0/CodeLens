"""Report which passages each analysis section would send to the model, and score them.

Free and offline: this runs CodeLens's own evidence selection (`context.request`)
on a snapshot and never calls a provider. Run it before and after a selection
change and compare the two scores.

    python tests/eval/evidence_report.py                            # capture this checkout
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
LOCK_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock"}
TEST_DIRS = {"tests", "test", "__tests__"}
IMPORT = re.compile(r"\s*(from\s+\S+\s+import\b|import\s|const\s+\w+\s*=\s*require\()")
# Strings CodeLens itself sends as instructions. Finding them in a passage means
# the model is being shown its own prompt instead of the repository's code.
PROMPT_TEXT = [text for pair in SECTIONS.values() for text in pair]


def is_lock(path: str) -> bool:
    name = path.rpartition("/")[2]
    return name in LOCK_FILES or name.endswith((".lock", ".min.js", ".min.css"))


def is_test(path: str) -> bool:
    *folders, name = path.split("/")
    return (
        any(folder in TEST_DIRS for folder in folders)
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

    A line ending in "(" after `from x import` opens a multi-line import; the
    lines up to the closing ")" count as imports too.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return 0.0
    count, open_paren = 0, False
    for line in lines:
        if open_paren or IMPORT.match(line):
            count += 1
            open_paren = (open_paren or line.rstrip().endswith("(")) and ")" not in line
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


def report(db: sqlite3.Connection, snapshot: str, budget: int, cases: dict[str, Any]) -> dict[str, Any]:
    sections: dict[str, Any] = {}
    for section in SECTIONS:
        _, evidence = request(db, snapshot, section, None, [], budget)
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
        # Only useful passages can meet an expectation: a keyword list that happens to
        # live in the expected file must not count as the model seeing that code.
        useful = [item for item in evidence if not is_noise(section, flags(item))]
        expectations = [
            {**expectation, "met": met(expectation, useful)}
            for expectation in cases.get("sections", {}).get(section, [])
        ]
        sections[section] = {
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
        print(
            f"== {name}: {len(section['passages'])} passages, {section['noise']} noise, "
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument(
        "--repo", type=Path, default=ROOT, help="local directory to capture (default: this repo)"
    )
    parser.add_argument("--home", type=Path, help="existing CODELENS_HOME to read instead of capturing")
    parser.add_argument("--session", help="session ID inside --home")
    parser.add_argument("--input-bytes", type=int, default=12000, help="evidence budget, as in settings")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="expectations file")
    parser.add_argument("--no-cases", action="store_true", help="report passages and noise only")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()
    if bool(args.home) != bool(args.session):
        parser.error("--home and --session go together.")
    cases = {} if args.no_cases else json.loads(args.cases.read_text())

    with tempfile.TemporaryDirectory() as tmp:
        if args.home:
            store = args.home / "data" / "codelens.sqlite3"
            sid = args.session
        else:
            temp = Path(tmp)
            locations = Locations(temp / "data", temp / "config", temp / "cache")
            sid = Browser(offline=True, locations=locations).open(str(args.repo))["session_id"]
            store = locations.data / "codelens.sqlite3"
        db = read_only(store)
        try:
            result = report(db, session(db, sid)["snapshot_id"], args.input_bytes, cases)
        finally:
            db.close()
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
    else:
        show(result)


if __name__ == "__main__":
    main()
