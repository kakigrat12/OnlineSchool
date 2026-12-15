import hashlib
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from onlineschool.domain import Submission


def stable_hash(value: object) -> str:
    data = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def submission_hash(submission: "Submission") -> str:
    return submission.content_hash
