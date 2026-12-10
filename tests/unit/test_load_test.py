"""The load test's own arithmetic and its fake model answer, which every reported number relies on."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from codelens.context import finish
from codelens.domain import Evidence

SCRIPT = Path(__file__).resolve().parents[1] / "load" / "load_test.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("load_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


load_test = load()


def test_percentiles_of_one_to_one_hundred_milliseconds() -> None:
    result = load_test.summarize([i / 1000 for i in range(1, 101)])
    assert result["n"] == 100
    assert result["mean"] == pytest.approx(50.5)
    assert result["p50"] == pytest.approx(50.5)
    assert result["p95"] == pytest.approx(95.05)
    assert result["p99"] == pytest.approx(99.01)
    assert result["max"] == pytest.approx(100.0)


def test_single_sample_throughput_and_error_rate() -> None:
    assert load_test.summarize([0.25])["p95"] == pytest.approx(250.0)
    result = load_test.summarize([0.1] * 10, wall=2.0, errors=1)
    assert result["throughput"] == pytest.approx(5.0)
    assert result["error_rate"] == pytest.approx(0.1)


def test_fake_model_answer_passes_citation_validation() -> None:
    evidence: list[Evidence] = [
        {"label": "E1", "path": "a.py", "start": 1, "end": 2, "chunk_id": 1, "text": "x"}
    ]
    pieces = load_test.fake_pieces(40)
    assert len(pieces) == 40
    assert finish("".join(pieces), "api", evidence).endswith("[E1] a.py:L1-L2")
