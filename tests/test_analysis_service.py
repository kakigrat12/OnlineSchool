from dataclasses import asdict, replace

import pytest

from onlineschool.analysis.analyzers import LengthAnalyzer, TemplateAnalyzer
from onlineschool.domain import Assignment, AnalysisContext
from onlineschool.errors import AnalysisError
from onlineschool.hashing import submission_hash, stable_hash
from onlineschool.ingestion.mappers import to_domain
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.analysis import AnalysisService


@pytest.fixture
def submission(submission_input):
    return replace(
        to_domain(submission_input),
        code="from typing import Iterable\n\nprint('Hello, World!')",
    )


@pytest.fixture
def context():
    return AnalysisContext(
        assignment=Assignment(
            assignment_id="assignment-01",
            allowed_template="from typing import Iterable\n",
            requirements=("Наличие функции solve",),
        )
    )


@pytest.fixture
def repository(submission):
    repository = InMemorySubmissionRepository()
    repository.add(submission)
    return repository


@pytest.mark.parametrize(
    "analyzer, expected_kind, expected_evidence",
    [
        (
            LengthAnalyzer(),
            "rubric_feedback",
            [("text", 1, 1), ("text", 2, 2),
             ("code", 1, 1), ("code", 3, 3)],
        ),
        (
            TemplateAnalyzer(),
            "similarity",
            [("code", 1, 1)],
        ),
    ],
)
def test_analyzer_contract(
    analyzer, expected_kind, expected_evidence,
    submission, repository, context,
):
    service = AnalysisService(
        repository,
        {analyzer.analyzer_id: analyzer},
    )

    before = asdict(submission)

    report = service.analyze(
        submission.submission_id,
        analyzer.analyzer_id,
        context,
    )

    assert report.submission_id == submission.submission_id
    assert report.submission_hash == submission_hash(submission)
    assert report.analyzer_id == analyzer.analyzer_id
    assert report.analyzer_version == analyzer.analyzer_version
    assert report.config_hash == stable_hash(context.config_payload())

    finding = report.findings[0]

    assert finding.kind == expected_kind
    assert finding.score is None
    assert finding.explanation

    assert [
        (e.field, e.start_line, e.end_line)
        for e in finding.evidence
    ] == expected_evidence

    assert asdict(submission) == before


def test_analyzer_error(submission, repository, context):
    class BrokenAnalyzer(LengthAnalyzer):
        def analyze(self, submission, context):
            raise RuntimeError("Analyzer error")

    service = AnalysisService(
        repository,
        {"length": BrokenAnalyzer()},
    )

    with pytest.raises(AnalysisError) as exc_info:
        service.analyze(submission.submission_id, "length", context)

    assert exc_info.value.code == "analyzer_failed"


@pytest.mark.parametrize(
    "target, changes",
    [
        ("finding", {"score": 2.0}),
        ("finding", {"score": True}),
        ("finding", {"score": float("nan")}),
        ("finding", {"explanation": ""}),
        ("finding", {"kind": "unknown"}),
        ("report", {"report_id": ""}),
        ("report", {"review_required": 1}),
        ("report", {"created_at": "invalid"}),
        ("report", {"created_at": "2026-12-13T12:00:00"}),
        ("evidence", {"end_line": 99999}),
        ("evidence", {"start_line": 1.0}),
        ("evidence", {"start_line": True}),
        ("evidence", {"submission_id": "unknown"}),
    ],
)
def test_invalid_report(submission, repository, context, target, changes):
    class InvalidAnalyzer(LengthAnalyzer):
        def analyze(self, submission, context):
            report = super().analyze(submission, context)

            if target == "report":
                return replace(report, **changes)

            finding = report.findings[0]

            if target == "finding":
                finding = replace(finding, **changes)
            else:
                evidence = replace(finding.evidence[0], **changes)
                finding = replace(finding, evidence=(evidence,))

            return replace(report, findings=(finding,))

    service = AnalysisService(
        repository,
        {"length": InvalidAnalyzer()},
    )

    with pytest.raises(AnalysisError) as exc_info:
        service.analyze(submission.submission_id, "length", context)

    assert exc_info.value.code == "invalid_report"