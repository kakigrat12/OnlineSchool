from abc import ABC, abstractmethod
from collections.abc import Iterator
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
        for submission in submissions:
            if submission.assignment_id == assignment_id:
                yield submission


class JobRepository(ABC):

    @abstractmethod
    def get(self, job_id: str) -> AnalysisJob | None:
        ...

    @abstractmethod
    def add(self, job: AnalysisJob) -> None:
        ...

    @abstractmethod
    def update(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        ...

    @abstractmethod
    def get_report(self, job_id: str) -> AnalysisReport | None:
        ...


class InMemoryJobRepository(JobRepository):
    def __init__(self) -> None:
        self._jobs: dict[str, AnalysisJob] = {}
        self._reports: dict[str, AnalysisReport] = {}

    def get(self, job_id: str) -> AnalysisJob | None:
        return self._jobs.get(job_id)

    def add(self, job: AnalysisJob) -> None:
        if job.job_id in self._jobs:
            raise ValueError("Задание уже существует")
        if job.status != JobStatus.QUEUED:
            raise ValueError("Новое задание должно ожидать выполнения")

        self._jobs[job.job_id] = job

    def update(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        current = self.get(job.job_id)
        if current is None:
            raise ValueError("Задание не найдено")
        if current.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            raise ValueError("Задание уже завершено")

        if (job.status == JobStatus.SUCCEEDED) != (report is not None):
            raise ValueError("Отчёт обязателен только для успешного задания")

        if report is not None:
            self._reports[job.job_id] = report
        self._jobs[job.job_id] = job

    def get_report(self, job_id: str) -> AnalysisReport | None:
        return self._reports.get(job_id)
