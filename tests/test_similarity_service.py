from dataclasses import replace
from unittest.mock import patch

import pytest

from onlineschool.domain import AnalysisContext, Assignment
from onlineschool.analysis.features import InvalidSourceError
from onlineschool.hashing import submission_hash
from onlineschool.ingestion.mappers import to_domain
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.ingestion.schemas import SubmissionInput
from onlineschool.services.similarity import SimilarityService


@pytest.fixture
def context() -> AnalysisContext:
    return AnalysisContext(
        assignment=Assignment(
            assignment_id="assignment-01",
            allowed_template="",
            requirements=(),
        )
    )


def test_top_k(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    repository = InMemorySubmissionRepository()
    service = SimilarityService(repository)

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )

    candidates = (
        submission,
        replace(
            submission,
            submission_id="sub-002",
            student_id="student-002",
        ),
        replace(
            submission,
            submission_id="sub-003",
            student_id="student-003",
            code="a = b + d",
        ),
        replace(
            submission,
            submission_id="sub-004",
        ),
        replace(
            submission,
            submission_id="sub-005",
            student_id="student-005",
            assignment_id="assignment-02",
        ),
        replace(
            submission,
            submission_id="sub-006",
            student_id="student-006",
            code="print(42)",
        ),
    )

    for candidate in candidates:
        repository.add(candidate)

    result = service.compare(submission, context, k=2)

    assert result.comparison_count == 3
    assert len(result.matches) == 2

    assert [
        (match.candidate_id, match.score)
        for match in result.matches
    ] == [
        ("sub-002", 1.0),
        ("sub-003", 0.5),
    ]

    indexed = service.compare(
        submission, context, k=2, use_index=True,
    )

    assert indexed == replace(result, comparison_count=2)

    result = service.compare(submission, context, k=1)

    assert len(result.matches) == 1
    assert result.matches[0].candidate_id == "sub-002"

    indexed = service.compare(
        submission, context, k=1, use_index=True,
    )

    assert indexed == replace(result, comparison_count=2)


def test_invalid_and_empty_candidates(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    repository = InMemorySubmissionRepository()
    service = SimilarityService(repository)

    submission = replace(
        to_domain(submission_input),
        code="",
    )

    repository.add(submission)

    repository.add(replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
        code="pass",
    ))

    repository.add(replace(
        submission,
        submission_id="sub-003",
        student_id="student-003",
        code="def broken(:",
    ))

    result = service.compare(submission, context)

    assert not result.matches
    assert result.comparison_count == 1

    assert len(result.undefined) == 1
    assert result.undefined[0].candidate_id == "sub-002"
    assert result.undefined[0].score is None

    assert len(result.errors) == 1
    assert result.errors[0].candidate_id == "sub-003"
    assert result.errors[0].explanation

    assert service.compare(
        submission, context, use_index=True,
    ) == result


def test_invalid_submission(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    service = SimilarityService(InMemorySubmissionRepository())

    submission = replace(
        to_domain(submission_input),
        code="def broken(:",
    )

    with pytest.raises(InvalidSourceError):
        service.compare(submission, context)


@pytest.mark.parametrize("use_index", [False, True])
def test_cache_configuration_change(
    submission_input: SubmissionInput,
    context: AnalysisContext,
    use_index: bool,
) -> None:
    repository = InMemorySubmissionRepository()
    service = SimilarityService(repository)

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )

    repository.add(submission)

    repository.add(replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
    ))

    first = service.compare(
        submission, context, use_index=use_index,
    )

    assert first.matches[0].score == 1.0

    changed_context = replace(
        context,
        assignment=replace(
            context.assignment,
            allowed_template="a = b + c",
        ),
    )

    second = service.compare(
        submission, changed_context, use_index=use_index,
    )

    assert not second.matches
    assert len(second.undefined) == 1
    assert second.undefined[0].score is None


def test_index_corpus_change(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    repository = InMemorySubmissionRepository()
    service = SimilarityService(repository)

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )
    repository.add(submission)

    first = service.compare(
        submission, context, use_index=True,
    )

    assert not first.matches

    repository.add(replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
    ))

    second = service.compare(
        submission, context, use_index=True,
    )

    assert len(second.matches) == 1
    assert second.matches[0].candidate_id == "sub-002"
    assert second.matches[0].score == 1.0


def test_repeated_search_reuses_submission_hashes(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    repository = InMemorySubmissionRepository()
    base = replace(to_domain(submission_input), code="a = b + c")
    for number in range(100):
        repository.add(replace(
            base,
            submission_id=f"sub-{number}",
            student_id=f"student-{number}",
        ))
    submission = repository.get("sub-0")
    assert submission is not None

    with patch(
        "onlineschool.services.similarity.submission_hash",
        wraps=submission_hash,
    ) as hash_submission:
        service = SimilarityService(repository)
        first = service.compare(submission, context)
        assert hash_submission.call_count == 100

        second = service.compare(submission, context)
        assert second == first
        assert hash_submission.call_count == 100


def test_invalid_k(
    submission_input: SubmissionInput,
    context: AnalysisContext,
) -> None:
    service = SimilarityService(InMemorySubmissionRepository())
    submission = to_domain(submission_input)

    with pytest.raises(ValueError):
        service.compare(submission, context, k=0)