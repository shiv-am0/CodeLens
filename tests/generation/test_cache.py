"""Section answers are looked up by a key built without selecting evidence."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from codelens import context, providers, settings
from codelens.application import Browser
from codelens.domain import Locations
from codelens.generation import Analysis


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Analysis, str, list[str]]:
    """A captured repository, settings, a fake provider stream and a log of evidence selections."""
    monkeypatch.delenv("CODELENS_OFFLINE", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "routes.py").write_text('@router.get("/items")\ndef items(): ...\n')
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    sid = Browser(offline=True, locations=locations).open(str(repo))["session_id"]
    settings.configure(locations, "ollama", "fake-model", None, 12000, 2048)

    def fake_stream(config: settings.Settings, messages: Any) -> Iterator[providers.Event]:
        yield providers.Event(text="Routes are defined in one file [E1].")
        yield providers.Event(usage={"eval_count": 8}, done=True)

    monkeypatch.setattr(providers, "stream", fake_stream)
    selections: list[str] = []
    select = context.request

    def counted(*args: Any, **kwargs: Any) -> Any:
        selections.append(args[2])
        return select(*args, **kwargs)

    monkeypatch.setattr(context, "request", counted)
    return Analysis(Browser(locations=locations)), sid, selections


def test_cache_hit_selects_no_evidence(setup: tuple[Analysis, str, list[str]]) -> None:
    analysis, sid, selections = setup
    first = analysis.run(sid, "api")
    assert not first["cached"] and selections == ["api"]
    second = analysis.run(sid, "api")
    assert second["cached"] and second["id"] == first["id"]
    assert selections == ["api"]  # The hit did not select evidence again.


def test_changed_selection_code_is_a_miss(
    setup: tuple[Analysis, str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis, sid, selections = setup
    analysis.run(sid, "api")
    monkeypatch.setattr(context, "SELECTION_FINGERPRINT", "code changed")
    assert not analysis.run(sid, "api")["cached"]
    assert selections == ["api", "api"]


def test_regenerate_selects_and_generates_again(setup: tuple[Analysis, str, list[str]]) -> None:
    analysis, sid, selections = setup
    first = analysis.run(sid, "api")
    again = analysis.run(sid, "api", regenerate=True)
    assert not again["cached"] and again["id"] != first["id"] and selections == ["api", "api"]


def test_key_depends_on_snapshot_section_settings_and_code(monkeypatch: pytest.MonkeyPatch) -> None:
    config = {
        "provider": "ollama",
        "model": "m",
        "endpoint": "e",
        "input_bytes": 12000,
        "output_tokens": 2048,
    }
    base = context.section_key("snap", "api", config)
    assert base == context.section_key("snap", "api", dict(config))
    assert base != context.section_key("other-snap", "api", config)
    assert base != context.section_key("snap", "database", config)
    assert base != context.section_key("snap", "api", {**config, "input_bytes": 24000})
    monkeypatch.setattr(context, "SELECTION_FINGERPRINT", "code changed")
    assert base != context.section_key("snap", "api", config)


def test_fingerprint_covers_the_selection_modules() -> None:
    import hashlib

    from codelens import retrieval

    source = Path(context.__file__).read_bytes() + Path(retrieval.__file__).read_bytes()
    assert hashlib.sha256(source).hexdigest() == context.SELECTION_FINGERPRINT


def test_an_assistants_saved_answer_is_never_a_cache_hit(setup: tuple[Analysis, str, list[str]]) -> None:
    """Host-saved rows use their own cache key, so analyze still generates its own answer."""
    analysis, sid, selections = setup
    browser = analysis.browser
    snapshot = browser.evidence(sid, section="api")["snapshot_id"]
    evidence = [{"label": "E1", "path": "routes.py", "start": 1, "end": 2}]
    saved = browser.save_artifact(
        sid, snapshot, "api", "Routes live here [E1].", evidence, "host-1", "claude-code"
    )
    assert browser.artifact(sid, "api")["id"] == saved["id"]
    selections.clear()
    generated = analysis.run(sid, "api")
    assert not generated["cached"] and generated["origin"] != "mcp" and selections == ["api"]
    assert browser.artifact(sid, "api")["id"] == generated["id"]  # The newest answer is shown.
