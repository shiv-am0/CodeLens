"""`codelens --version` reports the installed distribution and touches no user data."""

import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from codelens.cli import DISTRIBUTION


def test_version_matches_the_installed_distribution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    result = subprocess.run(
        [str(Path(sys.executable).with_name("codelens")), "--version"],
        env={"PATH": os.defpath, "CODELENS_HOME": str(home)},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"codelens {version(DISTRIBUTION)}\n"
    assert not home.exists()  # Printing the version must not create a store.
