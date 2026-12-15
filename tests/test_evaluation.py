import pytest

from onlineschool.analysis.comparison import requires_review
from onlineschool.evaluation.metrics import (
    QualityMetrics,
    candidate_recall,
    evaluate,
    select_threshold,
)


def test_quality_metrics() -> None:
    metrics = evaluate([
        (True, 1.0),
        (True, 0.6),
        (True, 0.2),
        (True, None),
        (False, 0.8),
        (False, 0.1),
        (False, None),
    ], threshold=0.6)

    assert metrics == QualityMetrics(tp=2, tn=2, fp=1, fn=2, undefined=2)
    assert metrics.precision == pytest.approx(2 / 3)
    assert metrics.recall == pytest.approx(0.5)
    assert metrics.f1 == pytest.approx(4 / 7)
    assert metrics.undefined_rate == pytest.approx(2 / 7)


def test_no_positive_predictions() -> None:
    metrics = evaluate([(False, 0.0), (False, None)], 0.5)

    assert metrics.precision == metrics.recall == metrics.f1 == 0.0
    assert metrics.undefined_rate == 0.5


def test_select_threshold() -> None:
    pairs = [(True, 0.9), (True, 0.7), (False, 0.4)]

    assert select_threshold(pairs) == 0.7


def test_threshold_tie() -> None:
    pairs = [(True, 1.0), (True, 0.5), (False, 0.5), (False, 0.5)]

    assert select_threshold(pairs) == 1.0


@pytest.mark.parametrize("threshold", [0.0, -0.1, 1.1, float("nan")])
def test_invalid_threshold(threshold: float) -> None:
    with pytest.raises(ValueError):
        evaluate([(True, 1.0)], threshold)


def test_empty_pairs() -> None:
    with pytest.raises(ValueError):
        select_threshold([])


def test_requires_review() -> None:
    assert requires_review(0.6, 0.6)
    assert not requires_review(0.5, 0.6)
    assert not requires_review(None, 0.6)
    assert not requires_review(1.0, None)


@pytest.mark.parametrize("reference, indexed, expected", [
    ({"a", "b"}, {"a", "b", "c"}, 1.0),
    ({"a", "b"}, {"a"}, 0.5),
    ({"a", "b"}, set(), 0.0),
    (set(), set(), None),
])
def test_candidate_recall(reference, indexed, expected) -> None:
    assert candidate_recall(reference, indexed) == expected
