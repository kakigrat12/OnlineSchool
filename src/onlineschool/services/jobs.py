from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport
from onlineschool.execution import JobExecutor
from onlineschool.repository import JobRepository
from onlineschool.services.analysis import AnalysisService


class JobService:
    def __init__(
        self,
        analysis_service: AnalysisService,
        jobs: JobRepository,
        executor: JobExecutor,
    ) -> None:
        self._analysis_service = analysis_service
        self._jobs = jobs
        self._executor = executor

    def submit(
        self,
        submission_id: str,
        analyzer_id: str,
        context: AnalysisContext,
    ) -> AnalysisJob:
        submission, _ = self._analysis_service.resolve_inputs(
            submission_id, analyzer_id, context
        )
        job = AnalysisJob(
            submission_id=submission_id,
            submission_hash=submission.content_hash,
            analyzer_id=analyzer_id,
            config_hash=context.config_hash,
        )
        self._executor.enqueue(job, context)
        return job

    def get(self, job_id: str) -> AnalysisJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise ValueError("Задание не найдено")
        return job

    def cancel(self, job_id: str) -> None:
        self._executor.cancel(job_id)

    def get_report(self, job_id: str) -> AnalysisReport | None:
        return self._jobs.get_report(job_id)
