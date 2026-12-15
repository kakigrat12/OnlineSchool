import json
from pathlib import Path

from onlineschool.ingestion.adapter import SubmissionTestAdapter
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService
from onlineschool.ingestion.sources import JSONLSource


def main() -> None:
    data_dir = Path(__file__).resolve().parent.parent / "data"

    repository = InMemorySubmissionRepository()
    service = SubmissionService(repository)
    adapter = SubmissionTestAdapter(service)

    reports = {}

    for label, filename in (
        ("first_import", "submissions.jsonl"),
        ("repeat_import", "submissions.jsonl"),
        ("invalid_import", "invalid_submissions.jsonl"),
    ):
        reports[label] = adapter.import_source(
            JSONLSource(data_dir / filename)
        )

    print(json.dumps(
        {"imports": reports},
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
