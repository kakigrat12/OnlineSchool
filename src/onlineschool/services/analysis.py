from onlineschool.analyzers import Analyzer
from onlineschool.repository import SubmissionRepository
from onlineschool.domain import AnalysisContext, AnalysisReport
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

        report = analyzer.analyze(submission, context)

        return report
