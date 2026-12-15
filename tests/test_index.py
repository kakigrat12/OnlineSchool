from onlineschool.analysis.features import extract_features
from onlineschool.analysis.index import InvertedIndex


def test_index_candidates() -> None:
    first = extract_features("a = b + c", "")
    second = extract_features("a = b + d", "")
    third = extract_features("print(42)", "")

    index = InvertedIndex("config", (
        ("sub-001", first),
        ("sub-002", second),
        ("sub-003", third),
    ))

    assert index.candidate_ids(first) == {"sub-001", "sub-002"}
    assert index.candidate_ids(third) == {"sub-003"}


def test_empty_features() -> None:
    empty = extract_features("# comment", "")
    valid = extract_features("a = b + c", "")

    index = InvertedIndex("config", (
        ("sub-001", empty),
        ("sub-002", valid),
    ))

    assert index.candidate_ids(empty) == {"sub-001"}
    assert index.candidate_ids(valid) == {"sub-002"}


def test_template_exclusion() -> None:
    template = "from typing import Iterable"
    first = extract_features(f"{template}\na = b + c", template)
    second = extract_features(f"{template}\nprint(42)", template)

    index = InvertedIndex("config", (("sub-002", second),))

    assert not index.candidate_ids(first)