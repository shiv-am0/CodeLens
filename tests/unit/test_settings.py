"""Generation settings validation and the user settings file."""

from pathlib import Path

import pytest

from codelens.domain import Locations, PolicyError
from codelens.settings import Settings, configure, load

OPENAI = "https://api.openai.com"


def test_valid_settings_for_both_providers() -> None:
    Settings("openai", "some-model", OPENAI, 12000, 2048)
    Settings("ollama", "llama", "http://127.0.0.1:11434", 2048, 1)
    Settings("ollama", "llama", "http://[::1]:8080", 262144, 65536)


@pytest.mark.parametrize(
    ("provider", "model", "endpoint", "input_bytes", "output_tokens"),
    [
        ("anthropic", "m", OPENAI, 12000, 2048),  # unsupported provider
        ("openai", "  ", OPENAI, 12000, 2048),  # blank model ID
        ("openai", "m", "https://proxy.example", 12000, 2048),  # non-official endpoint
        ("ollama", "m", "http://192.0.2.1:11434", 12000, 2048),  # not loopback
        ("ollama", "m", "http://127.0.0.1:11434/api", 12000, 2048),  # path not allowed
        ("ollama", "m", "http://user:pw@127.0.0.1:11434", 12000, 2048),  # credentials
        ("ollama", "m", "ftp://127.0.0.1", 12000, 2048),  # scheme
        ("ollama", "m", "http://127.0.0.1:99999", 12000, 2048),  # invalid port
        ("openai", "m", OPENAI, 2047, 2048),  # input budget too small
        ("openai", "m", OPENAI, 12000, 0),  # output budget too small
    ],
)
def test_invalid_settings_are_rejected(
    provider: str, model: str, endpoint: str, input_bytes: int, output_tokens: int
) -> None:
    with pytest.raises(ValueError):
        Settings(provider, model, endpoint, input_bytes, output_tokens)


def locations(tmp_path: Path) -> Locations:
    return Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")


def test_configure_then_load_round_trip_uses_default_endpoint(tmp_path: Path) -> None:
    saved = configure(locations(tmp_path), "ollama", "llama", None, 4096, 512)
    assert saved["endpoint"] == "http://127.0.0.1:11434"
    assert load(locations(tmp_path)) == Settings("ollama", "llama", "http://127.0.0.1:11434", 4096, 512)
    assert (tmp_path / "config").stat().st_mode & 0o777 == 0o700


def test_load_requires_setup_and_rejects_corrupt_file(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="setup"):
        load(locations(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "generation.json").write_text('{"provider": "ollama"}')
    with pytest.raises(PolicyError, match="Invalid"):
        load(locations(tmp_path))
