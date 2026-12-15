import pytest
from pydantic import ValidationError

from onlineschool.ingestion.schemas import SubmissionInput


def test_missing_required_field(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data.pop("student_id")

    with pytest.raises(ValidationError) as exc_info:
        SubmissionInput.model_validate(data)

    assert exc_info.value.errors()[0]["loc"] == ("student_id",)


def test_unknown_field(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data["unknown_field"] = "some value"

    with pytest.raises(ValidationError) as exc_info:
        SubmissionInput.model_validate(data)

    assert exc_info.value.errors()[0]["loc"] == ("unknown_field",)


def test_empty_student_id(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data["student_id"] = "   "

    with pytest.raises(ValidationError) as exc_info:
        SubmissionInput.model_validate(data)

    assert exc_info.value.errors()[0]["loc"] == ("student_id",)


def test_timestamp_without_timezone(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data["submitted_at"] = "2026-10-25T18:30:00"

    with pytest.raises(ValidationError):
        SubmissionInput.model_validate(data)


def test_invalid_ai_declaration(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data["ai_declaration"]["tool"] = None

    with pytest.raises(ValidationError):
        SubmissionInput.model_validate(data)


def test_empty_submission(submission_input: SubmissionInput):
    data = submission_input.model_dump()
    data["text"] = ""
    data["code"] = "   "

    with pytest.raises(ValidationError):
        SubmissionInput.model_validate(data)
