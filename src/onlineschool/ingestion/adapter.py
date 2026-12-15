from onlineschool.errors import SubmissionError
from onlineschool.ingestion.mappers import to_domain
from onlineschool.ingestion.sources import SubmissionSource
from onlineschool.services.submission import (
    SubmissionService,
    Acceptance,
)
from onlineschool.ingestion.parser import parse_submission, validate_submission


class SubmissionTestAdapter:

    def __init__(self, service: SubmissionService) -> None:
        self.service = service

    def accept_payload(self, payload: object) -> Acceptance:
        source = validate_submission(payload)
        submission = to_domain(source)
        return self.service.accept(submission)

    def accept_raw_json(self, raw_json: str) -> Acceptance:
        source = parse_submission(raw_json)
        submission = to_domain(source)
        return self.service.accept(submission)

    def import_source(self, source: SubmissionSource) -> dict[str, object]:
        accepted: list[str] = []
        duplicate: list[str] = []
        errors: list[dict[str, object]] = []

        with source.open() as records:
            for record in records:
                try:
                    if record.error is not None:
                        raise record.error

                    result = self.accept_payload(record.raw)

                except SubmissionError as exc:
                    errors.append({
                        "line_no": record.line_no,
                        **exc.to_dict(),
                    })
                    continue

                if result.status == "accepted":
                    accepted.append(result.submission_id)
                else:
                    duplicate.append(result.submission_id)

        return {
            "accepted": accepted,
            "duplicate": duplicate,
            "errors": errors,
        }