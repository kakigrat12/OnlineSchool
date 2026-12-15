from dataclasses import dataclass
from typing import Literal

from onlineschool.domain import Submission
from onlineschool.errors import SubmissionError
from onlineschool.repository import SubmissionRepository


@dataclass(frozen=True, slots=True)
class Acceptance:
    status: Literal["accepted", "duplicate"]
    submission_id: str
    content_hash: str


def check_submission(submission: Submission, existing: Submission | None) -> Acceptance:
    if existing is not None and existing.content_hash != submission.content_hash:
        raise SubmissionError(
            code="conflict",
            field="submission_id",
            message="Для новой версии работы требуется новый submission_id",
        )

    return Acceptance(
        status="duplicate" if existing is not None else "accepted",
        submission_id=submission.submission_id,
        content_hash=submission.content_hash,
    )


class SubmissionService:
    def __init__(self, repository: SubmissionRepository) -> None:
        self._repository = repository

    def accept(self, submission: Submission) -> Acceptance:
        existing = self._repository.get(submission.submission_id)
        result = check_submission(submission, existing)
        if existing is None:
            self._repository.add(submission)
        return result
