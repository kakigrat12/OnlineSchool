from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import AbstractAsyncContextManager, nullcontext
from threading import Lock

from onlineschool.domain import AnalysisJob, AnalysisReport, JobStatus, Submission


class SubmissionRepository(ABC):

    @abstractmethod
    def get(self, submission_id: str) -> Submission | None:
        ...

    @abstractmethod
    def add(self, submission: Submission) -> None:
        ...

    @abstractmethod
    def get_by_assignment(
        self,
        assignment_id: str,
    ) -> Iterator[Submission]:
        ...


class InMemorySubmissionRepository(SubmissionRepository):
    def __init__(self) -> None:
        self._submissions: dict[str, Submission] = {}
        self._lock = Lock()

    def get(self, submission_id: str) -> Submission | None:
        with self._lock:
            return self._submissions.get(submission_id)

    def add(self, submission: Submission) -> None:
        with self._lock:
            if submission.submission_id in self._submissions:
                raise ValueError("Submission already exists")

            self._submissions[submission.submission_id] = submission

    def get_by_assignment(
        self,
        assignment_id: str,
    ) -> Iterator[Submission]:
        with self._lock:
            submissions = tuple(self._submissions.values())
        matching = (s for s in submissions if s.assignment_id == assignment_id)
        yield from sorted(matching, key=lambda s: s.submission_id)


class JobRepository(ABC):

    @abstractmethod
    async def get(self, job_id: str) -> AnalysisJob | None:
        ...

    @abstractmethod
    async def get_by_key(self, key: str) -> AnalysisJob | None:
        ...

    @abstractmethod
    async def next_attempt(self, job: AnalysisJob) -> int:
        ...

    @abstractmethod
    async def add(self, job: AnalysisJob, idempotency_key: str) -> bool:
        """Возвращает False, если ключ уже занят."""
        ...

    @abstractmethod
    async def update(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        ...

    @abstractmethod
    async def get_report(self, job_id: str) -> AnalysisReport | None:
        ...


JobTransaction = Callable[[], AbstractAsyncContextManager[JobRepository]]


class InMemoryJobRepository(JobRepository):
    def __init__(self) -> None:
        self._jobs: dict[str, AnalysisJob] = {}
        self._reports: dict[str, AnalysisReport] = {}
        self._keys: dict[str, str] = {}

    def transaction(self) -> nullcontext["InMemoryJobRepository"]:
        return nullcontext(self)

    async def get(self, job_id: str) -> AnalysisJob | None:
        return self._jobs.get(job_id)

    async def get_by_key(self, key: str) -> AnalysisJob | None:
        job_id = self._keys.get(key)
        return self._jobs[job_id] if job_id is not None else None

    async def next_attempt(self, job: AnalysisJob) -> int:
        attempts = (
            item.attempt_no for item in self._jobs.values() if item.matches_request(job)
        )
        return max(attempts, default=0) + 1

    async def add(self, job: AnalysisJob, idempotency_key: str) -> bool:
        if idempotency_key in self._keys:
            return False
        if job.job_id in self._jobs:
            raise ValueError("Задание уже существует")
        if job.status != JobStatus.QUEUED:
            raise ValueError("Новое задание должно ожидать выполнения")

        self._jobs[job.job_id] = job
        self._keys[idempotency_key] = job.job_id
        return True

    async def update(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        current = await self.get(job.job_id)
        if current is None:
            raise ValueError("Задание не найдено")
        if current.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            raise ValueError("Задание уже завершено")

        if (job.status == JobStatus.SUCCEEDED) != (report is not None):
            raise ValueError("Отчёт обязателен только для успешного задания")

        if report is not None:
            self._reports[job.job_id] = report
        self._jobs[job.job_id] = job

    async def get_report(self, job_id: str) -> AnalysisReport | None:
        return self._reports.get(job_id)
