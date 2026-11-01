from abc import ABC, abstractmethod
from uuid import UUID

from onlineschool.domain import Submission


class SubmissionRepository(ABC):

    @abstractmethod
    def get(self, submission_id: str) -> Submission | None:
        ...

    @abstractmethod
    def add(self, submission: Submission) -> None:
        ...


class InMemorySubmissionRepository(SubmissionRepository):
    def __init__(self) -> None:
        self._submissions: dict[str, Submission] = {}

    def get(self, submission_id: str) -> Submission | None:
        return self._submissions.get(submission_id)

    def add(self, submission: Submission) -> None:
        if submission.submission_id in self._submissions:
            raise ValueError("Submission already exists")

        self._submissions[submission.submission_id] = submission
