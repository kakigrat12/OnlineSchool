from collections.abc import Sequence, Set
from dataclasses import dataclass

from onlineschool.analysis.comparison import requires_review


LabeledScore = tuple[bool, float | None]


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


@dataclass(frozen=True, slots=True)
class QualityMetrics:
    tp: int
    tn: int
    fp: int
    fn: int
    undefined: int

    @property
    def precision(self) -> float:
        return _ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float:
        return _ratio(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float:
        return _ratio(
            2 * self.tp,
            2 * self.tp + self.fp + self.fn,
        )

    @property
    def undefined_rate(self) -> float:
        return _ratio(
            self.undefined,
            self.tp + self.tn + self.fp + self.fn,
        )


def evaluate(
    pairs: Sequence[LabeledScore],
    threshold: float,
) -> QualityMetrics:
    if not 0 < threshold <= 1:
        raise ValueError("Порог должен быть в диапазоне (0, 1]")

    if not pairs:
        raise ValueError("Набор пар не должен быть пустым")

    tp = tn = fp = fn = undefined = 0

    for actual, score in pairs:
        if score is None:
            undefined += 1

        predicted = requires_review(score, threshold)

        if actual:
            if predicted:
                tp += 1
            else:
                fn += 1
        elif predicted:
            fp += 1
        else:
            tn += 1

    return QualityMetrics(tp, tn, fp, fn, undefined)


def select_threshold(pairs: Sequence[LabeledScore]) -> float:
    thresholds: set[float] = {1.0}

    for _, score in pairs:
        if score is not None and score > 0:
            thresholds.add(score)

    return max(
        thresholds,
        key=lambda threshold: (
            evaluate(pairs, threshold).f1,
            threshold,
        ),
    )


def candidate_recall(
    reference: Set[str],
    indexed: Set[str],
) -> float | None:
    if not reference:
        return None

    return len(reference & indexed) / len(reference)
