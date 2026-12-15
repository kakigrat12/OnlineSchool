from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class AiDeclaration:
    used: bool
    tool: str | None
    purpose: str | None
    verified_by_student: bool


@dataclass(frozen=True, slots=True)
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


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    assignment: Assignment
    config_version: str = "1"
    review_threshold: float | None = None

    def __post_init__(self) -> None:
        threshold = self.review_threshold

        if threshold is not None and (
            type(threshold) not in (int, float)
            or not 0 < threshold <= 1
        ):
            raise ValueError(
                "Порог должен быть в диапазоне (0, 1]"
            )

    def feature_config_payload(self) -> dict[str, object]:
        return {
            "assignment": asdict(self.assignment),
            "config_version": self.config_version,
        }

    def config_payload(self) -> dict[str, object]:
        return {
            **self.feature_config_payload(),
            "review_threshold": self.review_threshold,
        }


@dataclass(frozen=True, slots=True)
class SimilarityResult:
    submission_id: str
    candidate_id: str
    score: float | None
    evidence: tuple[Evidence, ...]
    explanation: str