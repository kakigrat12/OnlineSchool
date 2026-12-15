from onlineschool.domain import Evidence, SimilarityResult
from onlineschool.analysis.features import CodeFeatures


EVIDENCE_LIMIT = 3


def requires_review(
    score: float | None,
    threshold: float | None,
) -> bool:
    return (
        threshold is not None
        and score is not None
        and score >= threshold
    )


def compare_features(
    submission_id: str,
    candidate_id: str,
    first: CodeFeatures,
    second: CodeFeatures,
) -> SimilarityResult:
    a = first.occurrences.keys()
    b = second.occurrences.keys()

    common = a & b
    union_size = len(a) + len(b) - len(common)
    score = len(common) / union_size if union_size else None

    evidence: list[Evidence] = []

    if score:
        ranges = dict.fromkeys(
            (first.occurrences[gram], second.occurrences[gram])
            for gram in sorted(common)[:EVIDENCE_LIMIT]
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
