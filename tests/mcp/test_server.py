"""The MCP tools, called in memory through the official SDK client."""

from pathlib import Path
from typing import Any

import pytest

from codelens.application import Browser
from codelens.domain import Locations
from codelens.mcp_server import MAX_TEXT, build, clip, page
from mcp import Client

ROUTES = 'from fastapi import APIRouter\n\nrouter = APIRouter()\n\n@router.get("/items")\ndef items(): ...\n'
READS = {"list_sessions", "list_files", "search_code", "read_source", "get_context", "read_artifact"}


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Path, Any]:
    repo = tmp_path / "project"
    repo.mkdir()
    (repo / "routes.py").write_text(ROUTES)
    (repo / "big.py").write_text("x = 'items'\n" * 4000)
    browser = Browser(
        offline=True, locations=Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    )
    return repo, build([repo], browser=browser)


async def call(client: Client, tool: str, **arguments: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, [getattr(c, "text", c) for c in result.content]
    assert isinstance(result.structured_content, dict)
    return result.structured_content


async def error(client: Client, tool: str, **arguments: Any) -> str:
    result = await client.call_tool(tool, arguments)
    assert result.is_error
    return " ".join(getattr(c, "text", "") for c in result.content)


@pytest.mark.anyio
async def test_tools_and_their_hints(workspace: tuple[Path, Any]) -> None:
    _, server = workspace
    async with Client(server) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == READS | {"open_repository", "refresh_repository", "save_artifact"}
    assert all(tools[name].annotations.read_only_hint for name in READS)
    save = tools["save_artifact"].annotations
    assert not save.read_only_hint and save.idempotent_hint and not save.destructive_hint
    assert tools["open_repository"].annotations.open_world_hint


@pytest.mark.anyio
async def test_open_search_context_save_and_read_back(workspace: tuple[Path, Any]) -> None:
    repo, server = workspace
    async with Client(server) as client:
        opened = await call(client, "open_repository", source=str(repo))
        session = opened["session_id"][:8]  # Prefixes work like in the CLI.
        assert (await call(client, "list_sessions"))["items"][0]["session_id"] == opened["session_id"]
        hits = (await call(client, "search_code", session=session, query="router"))["hits"]
        assert hits[0]["path"] == "routes.py"
        context = await call(client, "get_context", session="last", section="api")
        first = context["evidence"][0]
        assert first["label"] == "E1" and "chunk_id" not in first
        receipt = await call(
            client,
            "save_artifact",
            session=session,
            snapshot_id=context["snapshot_id"],
            section="api",
            content="`GET /items` is defined here [E1].",
            evidence=[{k: first[k] for k in ("label", "path", "start", "end")}],
            request_id="req-1",
            host="test-host",
            model="test-model",
        )
        assert receipt["created"] and receipt["origin"] == "mcp"
        saved = await call(client, "read_artifact", session=session, section="api")
    assert saved["id"] == receipt["id"] and saved["provenance"] == {
        "host": "test-host",
        "model": "test-model",
    }
    assert saved["body"].startswith("`GET /items` is defined here [E1].")


@pytest.mark.anyio
async def test_reads_are_capped(workspace: tuple[Path, Any]) -> None:
    repo, server = workspace
    async with Client(server) as client:
        session = (await call(client, "open_repository", source=str(repo)))["session_id"]
        read = await call(client, "read_source", session=session, path="big.py", start=1)
        assert (read["start"], read["end"], read["next_start"]) == (1, 200, 201)
        hits = await call(client, "search_code", session=session, query="items", limit=50)
        assert sum(len(h["text"]) for h in hits["hits"]) <= MAX_TEXT
        files = await call(client, "list_files", session=session, limit=1)
        assert len(files["items"]) == 1 and files["next_offset"] == 1


@pytest.mark.anyio
async def test_errors_reach_the_assistant_without_internals(
    workspace: tuple[Path, Any], tmp_path: Path
) -> None:
    repo, server = workspace
    outside = tmp_path / "outside"
    outside.mkdir()
    async with Client(server) as client:
        assert "Session not found" in await error(client, "search_code", session="0" * 32, query="x")
        assert "limited to" in await error(client, "open_repository", source=str(outside))
        await call(client, "open_repository", source=str(repo))
        assert "exactly one" in await error(client, "get_context", session="last")
        assert "validation" in (await error(client, "read_artifact", session="last", section="nope")).lower()


def test_clip_and_page() -> None:
    records = [{"text": "a" * 10}, {"text": "b" * 10}, {"path": "no-text"}]
    clipped, truncated = clip(records, budget=15)
    assert [r.get("text") for r in clipped] == ["a" * 10, "b" * 5, None] and truncated
    assert clipped[1]["text_truncated"] and records[1]["text"] == "b" * 10  # Inputs are not modified.
    assert page([{}] * 3, limit=3, offset=6)["next_offset"] == 9
    assert page([{}] * 2, limit=3, offset=6)["next_offset"] is None


@pytest.mark.anyio
async def test_unexpected_errors_stay_generic(tmp_path: Path) -> None:
    class Broken(Browser):
        def sessions(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
            raise RuntimeError("internal path /home/someone/secret")

    browser = Broken(offline=True, locations=Locations(tmp_path / "d", tmp_path / "c", tmp_path / "k"))
    async with Client(build([tmp_path], browser=browser)) as client:
        message = await error(client, "list_sessions")
    assert message == "Error executing tool list_sessions" and "secret" not in message
