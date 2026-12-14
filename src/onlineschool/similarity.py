from collections.abc import Set

from onlineschool.domain import Evidence, SimilarityResult
from onlineschool.features import CodeFeatures, NGram


EVIDENCE_LIMIT = 3


def jaccard(a: Set[NGram], b: Set[NGram]) -> float | None:
    common_size = len(a & b)
    union_size = len(a) + len(b) - common_size

    return common_size / union_size if union_size else None


def compare_features(
    submission_id: str,
    candidate_id: str,
    first: CodeFeatures,
    second: CodeFeatures,
) -> SimilarityResult:
    a = first.occurrences.keys()
    b = second.occurrences.keys()
    score = jaccard(a, b)

    evidence: list[Evidence] = []

    if score:
        common = sorted(a & b)[:EVIDENCE_LIMIT]
        ranges = dict.fromkeys(
            (first.occurrences[gram], second.occurrences[gram])
            for gram in common
        )

        for left, right in ranges:
            evidence.extend((
                Evidence(submission_id, "code", *left),
                Evidence(candidate_id, "code", *right),
            ))

    explanation = (
        "Недостаточно данных для сравнения."
        if score is None
        else f"Сходство по токеновым 3-граммам: {score:.3f}."
    )

    explanation += (
        f" Кандидат: {candidate_id}. "
        f"Исключённые строки шаблона: "
        f"{submission_id} — {first.template_ranges}; "
        f"{candidate_id} — {second.template_ranges}. "
        "Сходство не доказывает списывание."
    )

    return SimilarityResult(
        submission_id=submission_id,
        candidate_id=candidate_id,
        score=score,
        evidence=tuple(evidence),
        explanation=explanation,
    )