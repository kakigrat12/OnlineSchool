from datetime import datetime

from onlineschool.analyzers import Analyzer
from onlineschool.hashing import submission_hash, stable_hash
from onlineschool.repository import SubmissionRepository
from onlineschool.domain import AnalysisContext, AnalysisReport, Submission
from onlineschool.errors import AnalysisError

class AnalysisService:

    def __init__(
        self,
        repository: SubmissionRepository,
        analyzers: dict[str, Analyzer],
    ) -> None:
        self._repository = repository
        self._analyzers = dict(analyzers)

    def analyze(
            self,
            submission_id: str,
            analyzer_id: str,
            context: AnalysisContext,
    ) -> AnalysisReport:
        submission = self._repository.get(submission_id)

        if submission is None:
            raise AnalysisError(
                code="submission_not_found",
                message="Работа не найдена",
            )

        if submission.assignment_id != context.assignment.assignment_id:
            raise AnalysisError(
                code="assignment_mismatch",
                message="Контекст относится к другому заданию",
            )

        analyzer = self._analyzers.get(analyzer_id)

        if analyzer is None:
            raise AnalysisError(
                code="analyzer_not_found",
                message=f"Неизвестный анализатор: {analyzer_id}",
            )

        try:
            report = analyzer.analyze(submission, context)
        except Exception as exc:
            raise AnalysisError(
                code="analyzer_failed",
                message=f"Ошибка анализатора: {analyzer_id}",
            ) from exc

        self._validate_report(report, submission, context, analyzer)

        return report


    @staticmethod
    def _validate_report(
            report: AnalysisReport,
            submission: Submission,
            context: AnalysisContext,
            analyzer: Analyzer,
    ) -> None:
        if not isinstance(report, AnalysisReport):
            raise AnalysisError("invalid_report", "Неверный тип отчёта")

        if (
                report.submission_id != submission.submission_id
                or report.submission_hash != submission_hash(submission)
        ):
            raise AnalysisError("invalid_report", "Неверная сдача")

        if (
                report.analyzer_id != analyzer.analyzer_id
                or report.analyzer_version != analyzer.analyzer_version
        ):
            raise AnalysisError("invalid_report", "Неверный анализатор")

        if report.config_hash != stable_hash(context.config_payload()):
            raise AnalysisError("invalid_report", "Неверная конфигурация")

        line_counts = {
            "text": len(submission.text.splitlines()),
            "code": len(submission.code.splitlines()),
        }

        for finding in report.findings:
            for evidence in finding.evidence:
                if (
                        evidence.submission_id != submission.submission_id
                        or evidence.field not in line_counts
                        or not 1 <= evidence.start_line <= evidence.end_line
                               <= line_counts[evidence.field]
                ):
                    raise AnalysisError("invalid_report", "Некорректный Evidence")