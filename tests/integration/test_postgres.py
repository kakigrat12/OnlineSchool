import asyncio

import pytest
from sqlalchemy.exc import IntegrityError

from onlineschool.analysis.analyzers import LengthAnalyzer
from onlineschool.configuration import AppConfig
from onlineschool.database.backend import build_postgres_jobs, postgres_jobs
from onlineschool.database.jobs import SqlJobRepository
from onlineschool.database.session import create_session_factory
from onlineschool.database.submissions import SqlSubmissionRepository
from onlineschool.domain import AnalysisContext, AnalysisJob, Assignment, JobStatus
from onlineschool.ingestion.mappers import to_domain


pytestmark = pytest.mark.anyio


@pytest.fixture
def config():
    return AppConfig(
        repository="memory", source={"type": "jsonl", "path": ""},
        analyzers=["length"], queue_limit=1,
    )


@pytest.fixture
async def sessions(engine, submission_input):
    factory = create_session_factory(engine)
    async with factory.begin() as session:
        await SqlSubmissionRepository(session).add(to_domain(submission_input))
    return factory


@pytest.fixture
def context(submission_input):
    return AnalysisContext(Assignment(submission_input.assignment_id, "", ()))


async def test_atomic_report(sessions, submission_input, context):
    submission = to_domain(submission_input)
    report = LengthAnalyzer().analyze(submission, context)
    async with sessions.begin() as session:
        jobs = SqlJobRepository(session)
        for key in ("first", "second"):
            job = AnalysisJob(
                submission.submission_id, submission.content_hash, "length", context.config_hash
            )
            await jobs.add(job, key)
            running = job.start()
            await jobs.update(running)
            if key == "first":
                await jobs.update(running.finish(JobStatus.SUCCEEDED), report)

    # Повторный report_id нарушает первичный ключ при записи второго отчёта.
    async with sessions() as session:
        jobs = SqlJobRepository(session)
        with pytest.raises(IntegrityError):
            async with session.begin():
                await jobs.update(running.finish(JobStatus.SUCCEEDED), report)

    async with sessions() as session:
        jobs = SqlJobRepository(session)
        assert await jobs.get(running.job_id) == running
        assert await jobs.get_report(running.job_id) is None


async def test_restart(engine, sessions, config, context, submission_input):
    submission = to_domain(submission_input)
    queued = AnalysisJob(
        submission.submission_id, submission.content_hash, "length", context.config_hash
    )
    running = AnalysisJob(
        submission.submission_id, submission.content_hash, "length", context.config_hash,
        attempt_no=2,
    )
    async with sessions.begin() as session:
        jobs = SqlJobRepository(session)
        await jobs.add(queued, "queued")
        await jobs.add(running, "running")
        await jobs.update(running.start())

    async with postgres_jobs(config, sessions, [context]) as (service, executor):
        await executor.join()
        failed = await service.get(running.job_id)
        assert failed.status == JobStatus.FAILED
        assert failed.error_code == "interrupted"
        report = await service.get_report(queued.job_id)
        assert report is not None

    await engine.dispose()
    async with postgres_jobs(config, sessions, [context]) as (service, executor):
        await executor.join()
        assert await service.get(running.job_id) == failed
        assert await service.get_report(queued.job_id) == report
        retry = await service.submit(submission.submission_id, "length", context, "retry")
        assert retry.attempt_no == 3


async def test_concurrent_submission(sessions, config, context, submission_input, monkeypatch):
    first, first_executor = build_postgres_jobs(config, sessions)
    second, second_executor = build_postgres_jobs(config, sessions)
    barrier = asyncio.Barrier(2)
    get_by_key = SqlJobRepository.get_by_key

    async def lookup(self, key):
        job = await get_by_key(self, key)
        if job is None:
            await barrier.wait()
        return job

    # Оба исполнителя должны проверить ключ до первой вставки.
    monkeypatch.setattr(SqlJobRepository, "get_by_key", lookup)
    await first_executor.start()
    await second_executor.start()
    try:
        args = (submission_input.submission_id, "length", context, "same-key")
        async with asyncio.timeout(5):
            a, b = await asyncio.gather(first.submit(*args), second.submit(*args))
        assert a.job_id == b.job_id
    finally:
        await asyncio.gather(first_executor.stop(), second_executor.stop())

    async with sessions() as session:
        reports = await SqlJobRepository(session).get_reports(submission_input.submission_id)
        assert len(reports) == 1
