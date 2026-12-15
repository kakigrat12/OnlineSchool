from dataclasses import replace
from unittest.mock import patch

import pytest

from onlineschool.analysis.analyzers import SimilarityAnalyzer
from onlineschool.analysis.features import extract_features
from onlineschool.analysis.index import InvertedIndex
from onlineschool.domain import AnalysisContext, Assignment
from onlineschool.ingestion.mappers import to_domain
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.ingestion.schemas import SubmissionInput
from onlineschool.services.analysis import AnalysisService
from onlineschool.services.similarity import SimilarityService


def test_similarity_analyzer(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()
    analyzer = SimilarityAnalyzer(
        SimilarityService(repository)
    )
    service = AnalysisService(
        repository,
        {analyzer.analyzer_id: analyzer},
    )

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )

    candidate = replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
    )

    repository.add(submission)
    repository.add(candidate)

    context = AnalysisContext(
        assignment=Assignment(
            assignment_id=submission.assignment_id,
            allowed_template="",
            requirements=(),
        )
    )

    report = service.analyze(
        submission.submission_id,
        analyzer.analyzer_id,
        context,
    )

    assert report.analyzer_id == "similarity"

    finding = report.findings[0]

    assert finding.kind == "similarity"
    assert finding.score == 1.0
    assert finding.candidate_id == candidate.submission_id

    assert {
        evidence.submission_id
        for evidence in finding.evidence
    } == {
        submission.submission_id,
        candidate.submission_id,
    }


def test_invalid_source_report(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()
    analyzer = SimilarityAnalyzer(
        SimilarityService(repository)
    )
    service = AnalysisService(
        repository,
        {analyzer.analyzer_id: analyzer},
    )

    submission = replace(
        to_domain(submission_input),
        code="def broken(:",
    )

    repository.add(submission)

    context = AnalysisContext(
        assignment=Assignment(
            assignment_id=submission.assignment_id,
            allowed_template="",
            requirements=(),
        )
    )

    report = service.analyze(
        submission.submission_id,
        analyzer.analyzer_id,
        context,
    )

    finding = report.findings[0]

    assert finding.kind == "processing_error"
    assert finding.score is None
    assert not finding.evidence
    assert finding.explanation


@pytest.mark.parametrize(
    "candidate_code, threshold, expected",
    [
        ("a = b + d", 0.5, True),
        ("a = b + d", 0.6, False),
        ("a = b + c", 1.0, True),
        ("a = b + c", None, False),
        ("print(42)", 0.1, False),
        ("def broken(:", 0.1, False),
    ],
)
def test_review_required(
    submission_input: SubmissionInput,
    candidate_code: str,
    threshold: float | None,
    expected: bool,
) -> None:
    repository = InMemorySubmissionRepository()
    analyzer = SimilarityAnalyzer(
        SimilarityService(repository)
    )

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )

    candidate = replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
        code=candidate_code,
    )

    repository.add(submission)
    repository.add(candidate)

    context = AnalysisContext(
        assignment=Assignment(
            assignment_id=submission.assignment_id,
            allowed_template="",
            requirements=(),
        ),
        review_threshold=threshold,
    )

    report = analyzer.analyze(submission, context)

    assert report.review_required is expected


def test_threshold_does_not_invalidate_index(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()
    analyzer = SimilarityAnalyzer(
        SimilarityService(repository)
    )

    submission = replace(
        to_domain(submission_input),
        code="a = b + c",
    )

    repository.add(submission)

    repository.add(replace(
        submission,
        submission_id="sub-002",
        student_id="student-002",
        code="a = b + d",
    ))

    context = AnalysisContext(
        assignment=Assignment(
            assignment_id=submission.assignment_id,
            allowed_template="",
            requirements=(),
        ),
        review_threshold=0.5,
    )

    with patch(
        "onlineschool.services.similarity.extract_features",
        wraps=extract_features,
    ) as extract, patch(
        "onlineschool.services.similarity.InvertedIndex",
        wraps=InvertedIndex,
    ) as build:
        first = analyzer.analyze(submission, context)

        second = analyzer.analyze(
            submission,
            replace(context, review_threshold=0.6),
        )

        assert extract.call_count == 2
        assert build.call_count == 1

    assert first.review_required
    assert not second.review_required
    assert first.config_hash != second.config_hash
    assert first.findings == second.findings


@pytest.mark.parametrize(
    "threshold",
    [0.0, -0.1, 1.1, float("nan"), True],
)
def test_invalid_review_threshold(threshold: float) -> None:
    with pytest.raises(ValueError):
        AnalysisContext(
            assignment=Assignment(
                assignment_id="assignment-01",
                allowed_template="",
                requirements=(),
            ),
            review_threshold=threshold,
        )
