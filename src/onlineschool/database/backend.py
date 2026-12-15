from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from onlineschool.configuration import AnalysisConfig, build_analysis_service
from onlineschool.database.jobs import SqlJobRepository
from onlineschool.database.submissions import SqlSubmissionRepository
from onlineschool.domain import AnalysisContext, Submission
from onlineschool.errors import AnalysisError
from onlineschool.execution import JobExecutor
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.jobs import JobService


def build_postgres_jobs(
    config: AnalysisConfig, sessions: async_sessionmaker[AsyncSession]
) -> tuple[JobService, JobExecutor]:
    submissions = InMemorySubmissionRepository()
    analysis = build_analysis_service(submissions, config.analyzers)

    @asynccontextmanager
    async def transaction():
        async with sessions.begin() as session:
            yield SqlJobRepository(session)

    def remember(submission: Submission) -> None:
        if submissions.get(submission.submission_id) is None:
            submissions.add(submission)

    async def load_submission(source: Submission | str) -> None:
        if isinstance(source, Submission):
            remember(source)
        elif submissions.get(source) is None:
            async with sessions() as session:
                submission = await SqlSubmissionRepository(session).get(source)
            if submission is None:
                raise AnalysisError("submission_not_found", "Работа не найдена")
            remember(submission)

    async def load_candidates(assignment_id: str) -> None:
        async with sessions() as session:
            repository = SqlSubmissionRepository(session)
            candidates = await repository.get_by_assignment(assignment_id)
        for candidate in candidates:
            remember(candidate)

    executor = JobExecutor(
        analysis,
        transaction,
        config.concurrency_limit,
        config.queue_limit,
        config.timeout_seconds,
        load_candidates,
    )
    return JobService(analysis, transaction, executor, load_submission), executor


@asynccontextmanager
async def postgres_jobs(
    config: AnalysisConfig,
    sessions: async_sessionmaker[AsyncSession],
    contexts: Iterable[AnalysisContext],
) -> AsyncIterator[tuple[JobService, JobExecutor]]:
    service, executor = build_postgres_jobs(config, sessions)
    available = {context.config_hash: context for context in contexts}
    async with sessions() as session:
        unfinished = await SqlJobRepository(session).get_unfinished()

    await executor.start()
    try:
        for job in unfinished:
            await service.restore(job, available.get(job.config_hash))
        yield service, executor
    finally:
        await executor.stop()
