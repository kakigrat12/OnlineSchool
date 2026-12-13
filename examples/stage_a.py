import json
from pathlib import Path

from onlineschool.adapter import SubmissionTestAdapter
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService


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
        with (data_dir / filename).open(encoding="utf-8") as file:
            reports[label] = adapter.import_jsonl(file)

    print(json.dumps(
        {"imports": reports},
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
