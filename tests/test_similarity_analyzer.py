from dataclasses import replace

from onlineschool.analysis.analyzers import SimilarityAnalyzer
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
