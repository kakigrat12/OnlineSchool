import pytest

from onlineschool.analysis.features import (
    InvalidSourceError,
    extract_features,
)


def test_formatting_does_not_change_features() -> None:
    first = extract_features("a = b + c", "")
    second = extract_features("a=b+c # comment", "")

    assert first.occurrences.keys() == second.occurrences.keys()
    assert len(first.occurrences) == 3


def test_template_exclusion() -> None:
    template = "from typing import Iterable"

    source = (
        "left = 1\n"
        f"{template}\n"
        "right = 2\n"
    )

    features = extract_features(source, template)

    assert features.template_ranges == ((2, 2),)
    assert len(features.occurrences) == 2

    assert set(features.occurrences.values()) == {
        (1, 1),
        (3, 3),
    }


@pytest.mark.parametrize("source", ["", "# comment", "pass"])
def test_empty_features(source: str) -> None:
    features = extract_features(source, "")

    assert not features.occurrences


def test_invalid_source() -> None:
    with pytest.raises(InvalidSourceError):
        extract_features("def broken(:", "")