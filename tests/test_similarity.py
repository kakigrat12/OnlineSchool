import pytest

from onlineschool.domain import Evidence
from onlineschool.analysis.features import extract_features
from onlineschool.analysis.comparison import compare_features


@pytest.mark.parametrize(
    "first, second, expected",
    [
        ("a = b + c", "a = b + c", 1.0),
        ("a = b + c", "a = b + d", 0.5),
        ("a = b + c", "print(42)", 0.0),
        ("", "a = b + c", 0.0),
        ("", "", None),
    ],
)
def test_similarity(
    first: str,
    second: str,
    expected: float | None,
) -> None:
    a = extract_features(first, "")
    b = extract_features(second, "")

    result = compare_features("sub-001", "sub-002", a, b)
    reverse = compare_features("sub-002", "sub-001", b, a)

    assert result.score == expected
    assert reverse.score == expected
    assert result.submission_id == "sub-001"
    assert result.candidate_id == "sub-002"
    assert result.explanation


def test_similarity_evidence() -> None:
    template = "from typing import Iterable"
    a = extract_features(f"{template}\na = b + c", template)
    b = extract_features(f"# comment\n{template}\na=b+c", template)

    result = compare_features("sub-001", "sub-002", a, b)

    assert result.score == 1.0
    assert result.evidence == (
        Evidence("sub-001", "code", 2, 2),
        Evidence("sub-002", "code", 3, 3),
    )
    assert "((1, 1),)" in result.explanation
    assert "((2, 2),)" in result.explanation


def test_template_only_similarity() -> None:
    template = "from typing import Iterable"
    a = extract_features(template, template)
    b = extract_features(template, template)

    result = compare_features("sub-001", "sub-002", a, b)

    assert result.score is None
    assert not result.evidence