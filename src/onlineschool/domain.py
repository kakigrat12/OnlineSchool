from dataclasses import asdict, dataclass
from functools import cached_property
from typing import Literal

from onlineschool.hashing import stable_hash


NGRAM_SIZE = 3


@dataclass(frozen=True, slots=True)
class AiDeclaration:
    used: bool
    tool: str | None
    purpose: str | None
    verified_by_student: bool


@dataclass(frozen=True)
class Submission:
    schema_version: int
    submission_id: str
    student_id: str
    assignment_id: str
    submitted_at: str
    text: str
    code: str
    template_id: str | None
    ai_declaration: AiDeclaration

    @cached_property
    def content_hash(self) -> str:
        return stable_hash(asdict(self))


@dataclass(frozen=True, slots=True)
class Assignment:
    assignment_id: str
    allowed_template: str
    requirements: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Evidence:
    submission_id: str
    field: Literal["text", "code"]
    start_line: int
    end_line: int


@dataclass(frozen=True, slots=True)
class Finding:
    kind: Literal[
        "similarity",
        "rubric_feedback",
        "processing_error",
    ]
    score: float | None
    evidence: tuple[Evidence, ...]
    explanation: str
    candidate_id: str | None = None


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    report_id: str
    submission_id: str
    submission_hash: str
    analyzer_id: str
    analyzer_version: str
    config_hash: str
    findings: tuple[Finding, ...]
    created_at: str
    review_required: bool


@dataclass(frozen=True)
class AnalysisContext:
    assignment: Assignment
    config_version: str = "1"
    review_threshold: float | None = None
    use_index: bool = True

    def __post_init__(self) -> None:
        threshold = self.review_threshold

        if threshold is not None and (
            type(threshold) not in (int, float)
            or not 0 < threshold <= 1
        ):
            raise ValueError(
                "Порог должен быть в диапазоне (0, 1]"
            )

    @cached_property
    def feature_config_hash(self) -> str:
        return stable_hash(self.feature_config_payload())

    @cached_property
    def config_hash(self) -> str:
        return stable_hash(self.config_payload())

    def feature_config_payload(self) -> dict[str, object]:
        return {
            "assignment_id": self.assignment.assignment_id,
            "allowed_template": self.assignment.allowed_template,
            "method": "tokenize",
            "ngram_size": NGRAM_SIZE,
            "feature_version": "1.1",
            "config_version": self.config_version,
        }

    def config_payload(self) -> dict[str, object]:
        return {
            **self.feature_config_payload(),
            "requirements": self.assignment.requirements,
            "use_index": self.use_index,
            "review_threshold": self.review_threshold,
        }


@dataclass(frozen=True, slots=True)
class SimilarityResult:
    submission_id: str
    candidate_id: str
    score: float | None
    evidence: tuple[Evidence, ...]
    explanation: str
