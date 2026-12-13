from dataclasses import dataclass
from typing import Literal

from onlineschool.domain import Submission
from onlineschool.repository import SubmissionRepository
from onlineschool.errors import SubmissionError
from onlineschool.hashing import submission_hash


@dataclass(frozen=True, slots=True)
class Acceptance:
    status: Literal["accepted", "duplicate"]
    submission_id: str
    content_hash: str


class SubmissionService:
    def __init__(self, repository: SubmissionRepository) -> None:
        self._repository = repository

    def accept(self, submission: Submission) -> Acceptance:
        content_hash = submission_hash(submission)

        existing = self._repository.get(submission.submission_id)

        if existing is not None:
            if submission_hash(existing) == content_hash:
                return Acceptance(
                    status="duplicate",
                    submission_id=existing.submission_id,
                    content_hash=content_hash,
                )

            raise SubmissionError(
                code="conflict",
                field="submission_id",
                message="Для новой версии работы требуется новый submission_id",
            )

        self._repository.add(submission)

        return Acceptance(
            status="accepted",
            submission_id=submission.submission_id,
            content_hash=content_hash,
        )
