import json
from copy import deepcopy
from dataclasses import asdict, replace

import pytest

from onlineschool.ingestion.adapter import SubmissionTestAdapter
from onlineschool.errors import SubmissionError
from onlineschool.ingestion.mappers import to_domain
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.ingestion.schemas import SubmissionInput
from onlineschool.services.submission import SubmissionService
from onlineschool.ingestion.sources import JSONLSource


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
    assert len(list(
        repository.get_by_assignment(submission.assignment_id)
    )) == 1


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


def test_import_jsonl(submission_input: SubmissionInput, tmp_path):
    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)
    adapter = SubmissionTestAdapter(service)

    data = submission_input.model_dump()
    second = {**data, "submission_id": "sub-002"}

    lines = [
        json.dumps(data),
        "{broken",
        json.dumps(data),
        json.dumps(second),
    ]

    path = tmp_path / "submissions.jsonl"
    path.write_text("\n".join(lines), encoding="utf-8")

    result = adapter.import_source(JSONLSource(path))

    assert result["accepted"] == ["sub-001", "sub-002"]
    assert result["duplicate"] == ["sub-001"]
    assert len(result["errors"]) == 1
    assert result["errors"][0]["line_no"] == 2
    assert result["errors"][0]["code"] == "invalid_json"


def test_accept_payload_preserves_input(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()
    adapter = SubmissionTestAdapter(SubmissionService(repository))
    payload = submission_input.model_dump()
    before = deepcopy(payload)

    result = adapter.accept_payload(payload)

    saved = repository.get(submission_input.submission_id)
    assert result.status == "accepted"
    assert result.submission_id == submission_input.submission_id
    assert saved == to_domain(submission_input)
    assert saved is not None
    assert asdict(saved) == before
    assert payload == before


def test_accept_payload_rejects_wrong_type(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()
    adapter = SubmissionTestAdapter(SubmissionService(repository))
    payload = submission_input.model_dump()
    payload["code"] = 123
    before = deepcopy(payload)

    with pytest.raises(SubmissionError) as exc_info:
        adapter.accept_payload(payload)

    error = exc_info.value.to_dict()
    assert error["code"] == "schema_error"
    assert error["field"] == "code"
    assert error["message"]
    assert repository.get(submission_input.submission_id) is None
    assert payload == before


def test_get_by_assignment(
    submission_input: SubmissionInput,
) -> None:
    repository = InMemorySubmissionRepository()

    first = to_domain(submission_input)

    second = replace(
        first,
        submission_id="sub-002",
        student_id="student-002",
    )

    third = replace(
        first,
        submission_id="sub-003",
        assignment_id="assignment-02",
    )

    repository.add(first)
    repository.add(second)
    repository.add(third)

    assert list(
        repository.get_by_assignment(first.assignment_id)
    ) == [first, second]

    assert list(
        repository.get_by_assignment("unknown")
    ) == []