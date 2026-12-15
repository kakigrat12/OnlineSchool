from collections.abc import Awaitable, Callable

from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport, JobStatus
from onlineschool.errors import AnalysisError, JobNotFoundError
from onlineschool.execution import JobExecutor
from onlineschool.repository import JobTransaction
from onlineschool.services.analysis import AnalysisService


class JobService:
    def __init__(
        self,
        analysis_service: AnalysisService,
        transaction: JobTransaction,
        executor: JobExecutor,
        load_submission: Callable[[str], Awaitable[None]] | None = None,
    ) -> None:
        self._analysis_service = analysis_service
        self._transaction = transaction
        self._load_submission = load_submission
        self._executor = executor

    async def _submission_hash(
        self, submission_id: str, analyzer_id: str, context: AnalysisContext
    ) -> str:
        if self._load_submission is not None:
            await self._load_submission(submission_id)
        submission, _ = self._analysis_service.resolve_inputs(
            submission_id, analyzer_id, context
        )
        return submission.content_hash

    async def submit(
        self,
        submission_id: str,
        analyzer_id: str,
        context: AnalysisContext,
        idempotency_key: str | None = None,
    ) -> AnalysisJob:
        job = AnalysisJob(
            submission_id=submission_id,
            submission_hash=await self._submission_hash(submission_id, analyzer_id, context),
            analyzer_id=analyzer_id,
            config_hash=context.config_hash,
        )
        key = job.job_id if idempotency_key is None else idempotency_key
        return await self._executor.enqueue(job, context, key)

    async def restore(self, job: AnalysisJob, context: AnalysisContext | None) -> None:
        if job.status == JobStatus.RUNNING:
            error = "interrupted"
        elif job.status != JobStatus.QUEUED:
            return
        elif context is None or context.config_hash != job.config_hash:
            error = "config_mismatch"
        else:
            try:
                content_hash = await self._submission_hash(
                    job.submission_id, job.analyzer_id, context
                )
            except AnalysisError as exc:
                error = exc.code
            else:
                if content_hash == job.submission_hash:
                    await self._executor.restore(job, context)
                    return
                error = "submission_mismatch"

        async with self._transaction() as jobs:
            await jobs.update(job.finish(JobStatus.FAILED, error))

    async def get(self, job_id: str) -> AnalysisJob:
        async with self._transaction() as jobs:
            job = await jobs.get(job_id)
        if job is None:
            raise JobNotFoundError("Задание не найдено")
        return job

    async def cancel(self, job_id: str) -> None:
        await self._executor.cancel(job_id)

    async def get_report(self, job_id: str) -> AnalysisReport | None:
        async with self._transaction() as jobs:
            return await jobs.get_report(job_id)
