import asyncio
from contextlib import asynccontextmanager
from threading import Event, Lock

import pytest

from onlineschool.analysis.analyzers import Analyzer
from onlineschool.domain import AnalysisContext, Assignment, JobStatus
from onlineschool.errors import QueueFullError
from onlineschool.execution import JobExecutor
from onlineschool.ingestion.mappers import to_domain
from onlineschool.repository import InMemoryJobRepository, InMemorySubmissionRepository
from onlineschool.services.analysis import AnalysisService
from onlineschool.services.jobs import JobService


class ControlledAnalyzer(Analyzer):
    analyzer_id = "controlled"
    analyzer_version = "1.0"

    def __init__(self, limit):
        self.limit = limit
        self.ready = Event()
        self.release = Event()
        self.lock = Lock()
        self.active = self.peak = self.calls = 0
        self.wait_for_cancel = False
        self.cancel_received = False
        self.fail_first = False

    def analyze(self, submission, context):
        with self.lock:
            self.calls += 1
            first = self.calls == 1
            self.active += 1
            self.peak = max(self.peak, self.active)
            if self.active == self.limit:
                self.ready.set()

        try:
            if first and self.fail_first:
                raise ValueError("Ошибка адаптера")

            signal = context.cancellation if self.wait_for_cancel else self.release
            if not signal.wait(timeout=3):
                raise TimeoutError("Не получен сигнал")
            if self.wait_for_cancel:
                self.cancel_received = True
            context.check_cancelled()
            return self._make_report(submission, context, ())
        finally:
            with self.lock:
                self.active -= 1


@pytest.fixture
def execution(submission_input):
    submission = to_domain(submission_input)
    submissions = InMemorySubmissionRepository()
    submissions.add(submission)
    context = AnalysisContext(Assignment(submission.assignment_id, "", ()))

    @asynccontextmanager
    async def run(limit=1, queue=20, timeout=5):
        analyzer = ControlledAnalyzer(limit)
        analysis = AnalysisService(submissions, {analyzer.analyzer_id: analyzer})
        jobs = InMemoryJobRepository()
        executor = JobExecutor(analysis, jobs, limit, queue, timeout)
        service = JobService(analysis, jobs, executor)

        def submit():
            return service.submit(submission.submission_id, analyzer.analyzer_id, context)

        tasks = asyncio.all_tasks()
        await executor.start()
        try:
            yield analyzer, service, submit
        finally:
            analyzer.release.set()
            await asyncio.wait_for(executor.stop(), timeout=5)
        assert analyzer.active == 0
        assert not asyncio.all_tasks() - tasks

    return run


def test_concurrency_limit(execution):
    async def run():
        async with execution(limit=3) as (analyzer, service, submit):
            jobs = [submit() for _ in range(20)]
            assert await asyncio.to_thread(analyzer.ready.wait, 2)

        assert analyzer.peak == 3
        assert all(service.get(job.job_id).status == JobStatus.SUCCEEDED for job in jobs)

    asyncio.run(run())


def test_queue_overflow(execution):
    async def run():
        async with execution(queue=1) as (analyzer, service, submit):
            submit()
            assert await asyncio.to_thread(analyzer.ready.wait, 2)
            waiting = submit()
            with pytest.raises(QueueFullError):
                submit()

        report = service.get_report(waiting.job_id)
        assert report.submission_hash == waiting.submission_hash

    asyncio.run(run())


def test_cancel_queued(execution):
    async def run():
        async with execution() as (analyzer, service, submit):
            job = submit()
            service.cancel(job.job_id)

        assert analyzer.calls == 0
        assert service.get(job.job_id).status == JobStatus.CANCELLED
        assert service.get(job.job_id).started_at is None

    asyncio.run(run())


def test_cancel_running(execution):
    async def run():
        async with execution() as (analyzer, service, submit):
            analyzer.wait_for_cancel = True
            job = submit()
            assert await asyncio.to_thread(analyzer.ready.wait, 2)
            service.cancel(job.job_id)

        assert analyzer.cancel_received
        assert service.get(job.job_id).status == JobStatus.CANCELLED
        assert service.get_report(job.job_id) is None

    asyncio.run(run())


def test_timeout(execution):
    async def run():
        async with execution(timeout=0.1) as (analyzer, service, submit):
            analyzer.wait_for_cancel = True
            job = submit()

        assert analyzer.cancel_received
        assert service.get(job.job_id).status == JobStatus.TIMED_OUT
        assert service.get_report(job.job_id) is None

    asyncio.run(run())


def test_analyzer_failure(execution):
    async def run():
        async with execution() as (analyzer, service, submit):
            analyzer.fail_first = True
            failed = submit()
            next_job = submit()

        result = service.get(failed.job_id)
        assert result.status == JobStatus.FAILED
        assert result.error_code == "analyzer_failed"
        assert service.get_report(next_job.job_id) is not None

    asyncio.run(run())
