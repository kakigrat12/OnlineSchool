import math
from datetime import datetime

from onlineschool.analysis.analyzers import Analyzer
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


    def _validate_report(
        self,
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

        if not all((report.report_id, report.analyzer_id, report.analyzer_version)):
            raise AnalysisError("invalid_report", "Отсутствуют идентификаторы")

        if type(report.review_required) is not bool:
            raise AnalysisError("invalid_report", "review_required должен быть bool")

        try:
            created_at = datetime.fromisoformat(report.created_at)
        except (ValueError, TypeError) as exc:
            raise AnalysisError("invalid_report", "Некорректная дата отчёта") from exc

        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise AnalysisError("invalid_report", "Отсутствует часовой пояс")

        line_counts_cache: dict[str, dict[str, int]] = {}

        for finding in report.findings:
            if finding.kind not in {
                "similarity", "rubric_feedback", "processing_error"
            }:
                raise AnalysisError("invalid_report", "Неизвестный вид Finding")

            score = finding.score
            if score is not None and (
                type(score) not in (int, float)
                or not math.isfinite(score)
                or not 0 <= score <= 1
            ):
                raise AnalysisError("invalid_report", "Некорректный score")

            if not isinstance(finding.explanation, str) or not finding.explanation.strip():
                raise AnalysisError("invalid_report", "Отсутствует пояснение")

            allowed_submissions = {
                submission.submission_id: submission,
            }

            if finding.candidate_id is not None:
                candidate = self._repository.get(
                    finding.candidate_id
                )

                if (
                    finding.kind not in (
                        "similarity", "processing_error"
                    )
                    or candidate is None
                    or candidate.submission_id
                        == submission.submission_id
                    or candidate.assignment_id
                        != submission.assignment_id
                    or candidate.student_id
                        == submission.student_id
                ):
                    raise AnalysisError(
                        "invalid_report",
                        "Некорректная работа-кандидат",
                    )

                allowed_submissions[
                    candidate.submission_id
                ] = candidate

            for evidence in finding.evidence:
                source = allowed_submissions.get(
                    evidence.submission_id
                )

                if source is None:
                    raise AnalysisError(
                        "invalid_report",
                        "Неизвестная работа в Evidence",
                    )

                if source.submission_id not in line_counts_cache:
                    line_counts_cache[source.submission_id] = {
                        "text": len(source.text.splitlines()),
                        "code": len(source.code.splitlines()),
                    }

                line_counts = line_counts_cache[source.submission_id]

                if (
                    evidence.field not in line_counts
                    or type(evidence.start_line) is not int
                    or type(evidence.end_line) is not int
                    or not 1 <= evidence.start_line
                        <= evidence.end_line
                        <= line_counts[evidence.field]
                ):
                    raise AnalysisError(
                        "invalid_report",
                        "Некорректный Evidence",
                    )
