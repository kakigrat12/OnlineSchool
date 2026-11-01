import json
from dataclasses import replace

import pytest

from onlineschool.adapter import SubmissionTestAdapter
from onlineschool.errors import SubmissionError
from onlineschool.mappers import to_domain
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.schemas import SubmissionInput
from onlineschool.service import SubmissionService


def test_accept_new_submission(submission_input: SubmissionInput):
    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)

    submission = to_domain(submission_input)
    result = service.accept(submission)

    assert result.status == "accepted"
    assert repository.get(submission.submission_id) == submission


def test_accept_duplicate(submission_input: SubmissionInput):
    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)

    submission = to_domain(submission_input)

    result1 = service.accept(submission)
    result2 = service.accept(submission)

    assert result1.status == "accepted"
    assert result2.status == "duplicate"
    assert result1.content_hash == result2.content_hash
    assert len(repository._submissions) == 1


def test_accept_conflict(submission_input: SubmissionInput):
    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)

    submission = to_domain(submission_input)
    changed_submission = replace(submission, text="Другой текст")

    service.accept(submission)

    with pytest.raises(SubmissionError) as exc_info:
        service.accept(changed_submission)

    assert exc_info.value.code == "conflict"
    assert repository.get(submission.submission_id) == submission


def test_import_jsonl(submission_input: SubmissionInput):
    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)
    adapter = SubmissionTestAdapter(service)

    data = submission_input.model_dump()

    second = data.copy()
    second["submission_id"] = "sub-002"

    lines = [
        json.dumps(data),
        "{broken",
        json.dumps(data),
        json.dumps(second),
    ]

    result = adapter.import_jsonl(lines)

    assert result["accepted"] == ["sub-001", "sub-002"]
    assert result["duplicate"] == ["sub-001"]
    assert len(result["errors"]) == 1
    assert result["errors"][0]["line_no"] == 2
    assert result["errors"][0]["code"] == "invalid_json"
