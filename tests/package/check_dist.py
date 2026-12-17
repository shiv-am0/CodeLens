"""Install each built distribution into a fresh virtual environment and use it.

    python tests/package/check_dist.py dist/

For every wheel and sdist in the folder: create a venv in a temporary directory
outside the checkout (so nothing from the source tree can leak in), install the
file, check its metadata, then run --version, doctor, open and search with an
isolated CODELENS_HOME and offline mode. Exits non-zero on the first failure.
Run by CI after `python -m build`; needs network access to install dependencies.
"""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DISTRIBUTION = "codelens-terminal"  # The command and import name stay `codelens`.
FILE_PREFIX = DISTRIBUTION.replace("-", "_")  # Wheel and sdist file names use underscores.

# Runs inside the fresh venv: what the installed distribution reports about itself.
METADATA_PROBE = """
import importlib.metadata as m, json, sys
d = m.metadata(sys.argv[1])
print(json.dumps({"name": d["Name"], "version": d["Version"], "license": d["License-Expression"],
                  "files": [str(f) for f in m.files(sys.argv[1])]}))
"""


# Runs inside the fresh venv after the [mcp] extra is installed: launch the installed
# `codelens mcp serve` over stdio with the official client and print its tool names.
MCP_PROBE = """
import json, sys
import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters

async def main():
    params = StdioServerParameters(command=sys.argv[1], args=["mcp", "serve"], cwd=sys.argv[2],
                                   env={"CODELENS_HOME": sys.argv[3], "CODELENS_OFFLINE": "1"})
    async with Client(params) as client:
        print(json.dumps(sorted(tool.name for tool in (await client.list_tools()).tools)))

anyio.run(main)
"""
MCP_TOOLS = [
    "get_context",
    "list_files",
    "list_sessions",
    "open_repository",
    "read_artifact",
    "read_source",
    "refresh_repository",
    "save_artifact",
    "search_code",
]


# Runs inside the fresh venv after the [tui] extra is installed: drive the installed TUI
# headlessly with Textual's test pilot, open the given session and quit with `q`.
TUI_PROBE = """
import asyncio, sys
from codelens.application import Browser
from codelens.tui import CodeLensApp, SessionView

async def main():
    app = CodeLensApp(Browser(offline=True), sys.argv[1])
    async with app.run_test() as pilot:
        await pilot.pause()
        assert isinstance(app.screen, SessionView), app.screen
        await pilot.press("q")
    print("tui ok")

asyncio.run(main())
"""


def refuses_without_extra(codelens: Path, command: list[str], extra: str, env: dict[str, str]) -> None:
    """A core install must explain how to add an optional extra: exit 2 naming `[extra]`."""
    result = subprocess.run(
        [str(codelens), *command],
        env=env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    assert result.returncode == 2 and f"codelens-terminal[{extra}]" in result.stderr, result.stderr


def run(command: list[str], env: dict[str, str] | None = None) -> str:
    result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=600, check=False)
    if result.returncode:
        raise SystemExit(f"FAILED: {' '.join(command)}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def check(artifact: Path, expected_version: str) -> None:
    with tempfile.TemporaryDirectory(prefix="codelens-dist-") as name:
        tmp = Path(name)
        venv.create(tmp / "venv", with_pip=True)
        python = tmp / "venv" / "bin" / "python"
        codelens = tmp / "venv" / "bin" / "codelens"
        run([str(python), "-m", "pip", "install", "--quiet", str(artifact)])

        metadata = json.loads(run([str(python), "-c", METADATA_PROBE, DISTRIBUTION]))
        assert metadata["name"] == DISTRIBUTION, metadata["name"]
        assert metadata["version"] == expected_version, metadata["version"]
        assert metadata["license"] == "MIT", metadata["license"]
        assert any(f.endswith("LICENSE") for f in metadata["files"]), "LICENSE is not installed"
        assert not any(f.startswith(("tests/", "frontend/", "docs/")) for f in metadata["files"]), (
            "stray files"
        )

        repo = tmp / "repo"
        repo.mkdir()
        (repo / "app.py").write_text("def handler():\n    return 'socket timeout'\n")
        env = {"PATH": os.defpath, "CODELENS_HOME": str(tmp / "home"), "CODELENS_OFFLINE": "1"}
        assert run([str(codelens), "--version"], env) == f"codelens {expected_version}\n"
        assert json.loads(run([str(codelens), "doctor", "--json"], env))["schema"] >= 1
        sid = json.loads(run([str(codelens), "open", str(repo), "--json"], env))["session_id"]
        hits = json.loads(run([str(codelens), "search", sid, "socket timeout", "--json"], env))
        assert hits and hits[0]["path"] == "app.py", hits

        # The core install has neither optional extra: each command must explain how to add it.
        refuses_without_extra(codelens, ["mcp", "serve"], "mcp", env)
        refuses_without_extra(codelens, ["tui", sid], "tui", env)
        run([str(python), "-m", "pip", "install", "--quiet", f"{artifact}[mcp]"])
        tools = json.loads(run([str(python), "-c", MCP_PROBE, str(codelens), str(repo), str(tmp / "home")]))
        assert tools == MCP_TOOLS, tools
        run([str(python), "-m", "pip", "install", "--quiet", f"{artifact}[tui]"])
        assert run([str(python), "-c", TUI_PROBE, sid], env) == "tui ok\n"
        print(
            f"ok  {artifact.name}: metadata, --version, doctor, open, search, "
            "mcp extra (9 tools over stdio), tui extra (headless open and quit)"
        )


def main() -> None:
    dist = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    expected = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    artifacts = sorted(dist.glob(f"{FILE_PREFIX}-*.whl")) + sorted(dist.glob(f"{FILE_PREFIX}-*.tar.gz"))
    if len(artifacts) != 2:
        raise SystemExit(f"Expected one wheel and one sdist in {dist}, found {[a.name for a in artifacts]}")
    for artifact in artifacts:
        check(artifact.resolve(), expected)


if __name__ == "__main__":
    main()
