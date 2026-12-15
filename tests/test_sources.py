import json
from pathlib import Path
from unittest.mock import patch

import pytest

from onlineschool.ingestion.adapter import SubmissionTestAdapter
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService
from onlineschool.ingestion.sources import JSONLSource, InMemorySource


@pytest.mark.parametrize("source_type", [JSONLSource, InMemorySource])
def test_source_contract(source_type, submission_input, tmp_path):
    adapter = SubmissionTestAdapter(
        SubmissionService(InMemorySubmissionRepository())
    )

    data = submission_input.model_dump()

    records = [
        data,
        data,
        {**data, "code": 123},
        {**data, "text": "Изменённая работа"},
        {**data, "submission_id": "sub-002"},
    ]

    if source_type is JSONLSource:
        path = tmp_path / "submissions.jsonl"
        path.write_text(
            "\n".join(json.dumps(record) for record in records),
            encoding="utf-8",
        )
        source = JSONLSource(path)
    else:
        source = InMemorySource(records)

    result = adapter.import_source(source)

    assert result["accepted"] == ["sub-001", "sub-002"]
    assert result["duplicate"] == ["sub-001"]

    assert len(result["errors"]) == 2
    assert result["errors"][0]["code"] == "schema_error"
    assert result["errors"][1]["code"] == "conflict"


def test_invalid_json(submission_input, tmp_path):
    adapter = SubmissionTestAdapter(
        SubmissionService(InMemorySubmissionRepository())
    )

    path = tmp_path / "invalid.jsonl"
    path.write_text(
        "{broken\n" + json.dumps(submission_input.model_dump()),
        encoding="utf-8",
    )

    result = adapter.import_source(JSONLSource(path))

    assert result["accepted"] == ["sub-001"]
    assert len(result["errors"]) == 1
    assert result["errors"][0]["line_no"] == 1
    assert result["errors"][0]["code"] == "invalid_json"


@pytest.mark.parametrize("fail", [False, True])
def test_source_closes_file(tmp_path, fail):
    path = tmp_path / "submissions.jsonl"
    path.write_text("{}\n{}\n", encoding="utf-8")

    file = path.open(encoding="utf-8")
    source = JSONLSource(path)

    with patch.object(Path, "open", return_value=file):
        if fail:
            with pytest.raises(RuntimeError):
                with source.open() as records:
                    next(records)
                    raise RuntimeError("Test error")
        else:
            with source.open() as records:
                next(records)

    assert file.closed