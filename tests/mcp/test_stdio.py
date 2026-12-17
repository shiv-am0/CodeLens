"""The acceptance case: a real `codelens mcp serve` subprocess, driven by the official SDK client,
with the result read back by a separate CLI process while another CLI process writes."""

import json
import os
import subprocess
import sys
from pathlib import Path

import anyio
import pytest
from mcp.client.stdio import StdioServerParameters

from mcp import Client

CODELENS = str(Path(sys.executable).with_name("codelens"))


def environment(home: Path) -> dict[str, str]:
    # Offline: GitHub capture and inference are blocked, so nothing here touches the network.
    return {"PATH": os.defpath, "CODELENS_HOME": str(home), "CODELENS_OFFLINE": "1"}


@pytest.mark.anyio
async def test_stdio_server_round_trip_with_a_concurrent_cli_writer(tmp_path: Path) -> None:
    repo, home = tmp_path / "project", tmp_path / "home"
    repo.mkdir()
    (repo / "routes.py").write_text('@router.get("/items")\ndef items(): ...\n')
    params = StdioServerParameters(
        command=CODELENS, args=["mcp", "serve"], cwd=str(repo), env=environment(home)
    )
    async with Client(params) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        assert {"open_repository", "get_context", "save_artifact"} <= tools
        opened = (await client.call_tool("open_repository", {"source": "."})).structured_content
        assert opened is not None
        context = (
            await client.call_tool("get_context", {"session": "last", "section": "api"})
        ).structured_content
        assert context is not None
        first = context["evidence"][0]
        arguments = {
            "session": opened["session_id"],
            "snapshot_id": context["snapshot_id"],
            "section": "api",
            "content": "The only route is `GET /items` [E1].",
            "evidence": [{k: first[k] for k in ("label", "path", "start", "end")}],
            "request_id": "stdio-1",
        }
        # A CLI process captures the same folder (a write) while the server saves.
        writer = subprocess.Popen(
            [CODELENS, "open", str(repo), "--json"], env=environment(home), stdout=subprocess.PIPE
        )
        first_save = (await client.call_tool("save_artifact", arguments)).structured_content
        repeat = (await client.call_tool("save_artifact", arguments)).structured_content
        assert await anyio.to_thread.run_sync(writer.wait) == 0
    assert first_save is not None and repeat == {**first_save, "created": False}
    shown = subprocess.run(
        [CODELENS, "show", opened["session_id"][:8], "api", "--offline", "--json"],
        env=environment(home),
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    saved = json.loads(shown.stdout)
    assert saved["id"] == first_save["id"] and saved["origin"] == "mcp"
    assert saved["body"].startswith("The only route is `GET /items` [E1].")


def test_serve_without_the_extra_explains_how_to_install(tmp_path: Path) -> None:
    """With the SDK hidden, `mcp serve` exits 2 with install instructions."""
    guard = tmp_path / "guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(
        "import sys\nclass Hide:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'mcp' or name.startswith('mcp.'):\n"
        "            raise ModuleNotFoundError(f'No module named {name!r}', name=name)\n"
        "sys.meta_path.insert(0, Hide())\n"
    )
    result = subprocess.run(
        [CODELENS, "mcp", "serve"],
        env={**environment(tmp_path / "home"), "PYTHONPATH": str(guard)},
        capture_output=True,
        text=True,
        timeout=20,
        stdin=subprocess.DEVNULL,
        check=False,  # Exit code 2 is the expected result.
    )
    assert result.returncode == 2 and "codelens-terminal[mcp]" in result.stderr and result.stdout == ""
