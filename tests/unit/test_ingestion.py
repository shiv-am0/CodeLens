"""Source identity, exclusions and capture records that need no filesystem walk or network."""

import pytest

from codelens import ingestion
from codelens.domain import Capture, File


@pytest.mark.parametrize(
    ("url", "canonical"),
    [
        ("https://github.com/Octo/Hello-World", "https://github.com/octo/hello-world"),
        ("https://github.com/octo/repo.git", "https://github.com/octo/repo"),
        ("https://github.com/octo/repo/", "https://github.com/octo/repo"),
    ],
)
def test_github_identity_canonicalizes(url: str, canonical: str) -> None:
    assert ingestion.github_identity(url) == canonical


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/octo/repo",
        "git@github.com:octo/repo.git",
        "https://user:token@github.com/octo/repo",
        "https://github.com/octo/repo/tree/main",
        "https://gitlab.com/octo/repo",
        "https://github.com/octo/.git",
        "https://github.com/octo/..",
    ],
)
def test_github_identity_rejects_other_sources(url: str) -> None:
    with pytest.raises(ValueError):
        ingestion.github_identity(url)


@pytest.mark.parametrize("ref", ["", "-upload", "/abs", "a/../b", "with space", "x" * 256, "a;b"])
def test_invalid_refs_fail_before_any_request(ref: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*args: object) -> bytes:
        raise AssertionError("download must not run for an invalid ref")

    monkeypatch.setattr(ingestion, "download", no_network)
    with pytest.raises(ValueError, match="Invalid GitHub ref"):
        ingestion.remote_capture("https://github.com/octo/repo", ref)


@pytest.mark.parametrize(
    ("name", "skipped"),
    [
        (".env", True),
        (".github", True),
        ("node_modules", True),
        ("Server.PEM", True),
        ("data.sqlite3", True),
        ("src", False),
        ("main.py", False),
    ],
)
def test_excluded_names(name: str, skipped: bool) -> None:
    assert ingestion.excluded(name) is skipped


def test_file_capture_classifies_coverage() -> None:
    assert File.capture("a.py", b"print(1)\n").coverage == "full"
    assert File.capture("b.bin", b"a\0b").coverage == "binary"
    latin = File.capture("c.txt", "café".encode("latin-1"))
    assert (latin.coverage, latin.data) == ("non-utf8", None)
    assert latin.digest is not None


def test_manifest_is_order_independent_and_content_sensitive() -> None:
    a, b = File.capture("a.py", b"1"), File.capture("b.py", b"2")
    first = Capture("src", "local", "", [a, b]).manifest()
    assert first == Capture("src", "local", "", [b, a]).manifest()
    changed = Capture("src", "local", "", [a, File.capture("b.py", b"3")]).manifest()
    assert first != changed
