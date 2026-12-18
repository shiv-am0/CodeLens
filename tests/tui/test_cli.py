"""`codelens tui` as a command: argument handling and the missing-extra message, in fresh processes."""

import subprocess
import sys
from pathlib import Path

CODELENS = str(Path(sys.executable).with_name("codelens"))


def run(home: Path, *args: str, pythonpath: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {"CODELENS_HOME": str(home), "PATH": "/usr/bin:/bin"}
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    return subprocess.run(
        [CODELENS, "tui", *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        stdin=subprocess.DEVNULL,
        check=False,  # Non-zero exit codes are the results under test.
    )


def test_tui_without_the_extra_explains_how_to_install(tmp_path: Path) -> None:
    guard = tmp_path / "guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(
        "import sys\nclass Hide:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'textual' or name.startswith('textual.'):\n"
        "            raise ModuleNotFoundError(f'No module named {name!r}', name=name)\n"
        "sys.meta_path.insert(0, Hide())\n"
    )
    result = run(tmp_path / "home", pythonpath=guard)
    assert result.returncode == 2 and "codelens-terminal[tui]" in result.stderr and result.stdout == ""


def test_an_unknown_session_exits_before_the_screen_starts(tmp_path: Path) -> None:
    result = run(tmp_path / "home", "last")
    assert result.returncode == 3 and "No saved sessions yet" in result.stderr
