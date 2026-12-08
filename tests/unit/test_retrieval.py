"""Line splitting, chunking and query building shared by capture, citations and reads."""

import pytest

from codelens.retrieval import chunks, expression, lines


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", []),
        ("\n", ["\n"]),
        ("a", ["a"]),
        ("a\n", ["a\n"]),
        ("a\nb", ["a\n", "b"]),
        # CR stays part of the line, so exact reads reproduce CRLF files byte for byte.
        ("a\r\nb\r\n", ["a\r\n", "b\r\n"]),
    ],
)
def test_lines_keep_terminators_and_unterminated_last_line(text: str, expected: list[str]) -> None:
    assert lines(text) == expected
    assert "".join(lines(text)) == text


def test_chunks_split_every_80_lines_with_inclusive_ranges() -> None:
    rows = [f"{i}\n" for i in range(1, 171)]
    result = list(chunks(rows))
    assert [(start, end) for start, end, _ in result] == [(1, 80), (81, 160), (161, 170)]
    assert "".join(text for _, _, text in result) == "".join(rows)


def test_chunks_split_before_exceeding_8_kib() -> None:
    rows = ["x" * 4095 + "\n"] * 3  # 4096 bytes each
    assert [(s, e) for s, e, _ in chunks(rows)] == [(1, 2), (3, 3)]


def test_oversized_single_line_becomes_its_own_chunk() -> None:
    rows = ["short\n", "y" * 9000 + "\n", "tail\n"]
    assert [(s, e) for s, e, _ in chunks(rows)] == [(1, 1), (2, 2), (3, 3)]


def test_chunks_of_empty_file() -> None:
    assert list(chunks([])) == []


def test_expression_quotes_each_term_and_splits_on_punctuation() -> None:
    assert expression('snake_case OR "drop"') == '"snake" AND "case" AND "OR" AND "drop"'


@pytest.mark.parametrize("query", ["", "!!! ---", "x" * 513])
def test_expression_rejects_empty_or_long_queries(query: str) -> None:
    with pytest.raises(ValueError):
        expression(query)
