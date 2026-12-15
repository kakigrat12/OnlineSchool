from collections.abc import Awaitable, Callable

from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport, JobStatus, Submission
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
        load_submission: Callable[[Submission | str], Awaitable[None]] | None = None,
    ) -> None:
        self._analysis_service = analysis_service
        self._transaction = transaction
        self._load_submission = load_submission
        self._executor = executor

    async def _resolve_submission(
        self, source: Submission | str, analyzer_id: str, context: AnalysisContext
    ) -> Submission:
        if self._load_submission is not None:
            await self._load_submission(source)
        submission_id = source.submission_id if isinstance(source, Submission) else source
        submission, _ = self._analysis_service.resolve_inputs(
            submission_id, analyzer_id, context
        )
        return submission

    async def submit(
        self,
        submission: Submission | str,
        analyzer_id: str,
        context: AnalysisContext,
        idempotency_key: str | None = None,
    ) -> AnalysisJob:
        submission = await self._resolve_submission(submission, analyzer_id, context)
        job = AnalysisJob(
            submission_id=submission.submission_id,
            submission_hash=submission.content_hash,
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
                submission = await self._resolve_submission(
                    job.submission_id, job.analyzer_id, context
                )
            except AnalysisError as exc:
                error = exc.code
            else:
                if submission.content_hash == job.submission_hash:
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
