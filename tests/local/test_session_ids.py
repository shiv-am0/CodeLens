"""Commands accept `last` or a unique ID prefix wherever a session ID is expected."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from codelens import persistence
from codelens.application import Browser
from codelens.domain import Locations


def run(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(Path(sys.executable).with_name("codelens")), *args],
        env={"PATH": os.defpath, "CODELENS_HOME": str(home), "CODELENS_OFFLINE": "1"},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    (path / "app.py").write_text("def handler():\n    return 'socket timeout'\n")
    return path


def test_last_and_prefixes_name_sessions(tmp_path: Path, repo: Path) -> None:
    home = tmp_path / "home"
    empty = run(home, "files", "last")
    assert empty.returncode == 3 and "codelens open" in empty.stderr

    first = json.loads(run(home, "open", str(repo), "--json").stdout)["session_id"]
    second = json.loads(run(home, "open", str(repo), "--json").stdout)["session_id"]
    assert json.loads(run(home, "sessions", "resume", "last", "--json").stdout)["session_id"] == second
    hits = json.loads(run(home, "search", first[:8], "socket timeout", "--json").stdout)
    assert hits[0]["path"] == "app.py"
    assert run(home, "files", first, "--json").returncode == 0  # Full IDs still work.

    short = run(home, "files", first[:3])
    assert short.returncode == 2 and "at least 6 characters" in short.stderr
    for unknown in ("ffffffffff", "%%%%%%"):  # % must not act as a wildcard.
        assert run(home, "files", unknown).returncode == 3, unknown


def test_ambiguous_prefix_asks_for_more_characters(tmp_path: Path, repo: Path) -> None:
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    browser = Browser(offline=True, locations=locations)
    ids = [browser.open(str(repo))["session_id"] for _ in range(2)]
    # Random IDs never share a long prefix by chance, so give two sessions chosen ones.
    with persistence.connect(locations) as db:
        for old, new in zip(ids, ("abcdef0001", "abcdef0002"), strict=True):
            db.execute("UPDATE session SET id=? WHERE id=?", (new, old))
    with pytest.raises(ValueError, match="more than one session"):
        browser.resolve("abcdef000")
    assert browser.resolve("abcdef0002") == "abcdef0002"
    assert browser.resolve("last") == "abcdef0002"
