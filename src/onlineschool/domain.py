from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from enum import StrEnum
from functools import cached_property
from threading import Event
from typing import Literal
from uuid import uuid4

from onlineschool.errors import JobStateError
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


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True, slots=True)
class AnalysisJob:
    submission_id: str
    submission_hash: str
    analyzer_id: str
    config_hash: str

    job_id: str = field(default_factory=lambda: str(uuid4()))
    status: JobStatus = JobStatus.QUEUED
    attempt_no: int = 1

    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = None

    def matches_request(self, other: "AnalysisJob") -> bool:
        return (
            self.submission_hash == other.submission_hash
            and self.analyzer_id == other.analyzer_id
            and self.config_hash == other.config_hash
        )

    def start(self) -> "AnalysisJob":
        if self.status != JobStatus.QUEUED:
            raise ValueError("Задание не ожидает выполнения")

        return replace(
            self,
            status=JobStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
        )

    def finish(
        self,
        status: JobStatus,
        error_code: str | None = None,
    ) -> "AnalysisJob":
        if status not in (
            JobStatus.SUCCEEDED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
            JobStatus.TIMED_OUT,
        ):
            raise ValueError("Недопустимый конечный статус")

        if self.status == JobStatus.QUEUED:
            if status != JobStatus.CANCELLED and not (
                status == JobStatus.FAILED and error_code
            ):
                raise ValueError("До запуска допустима отмена или ошибка подготовки")
        elif self.status != JobStatus.RUNNING:
            raise JobStateError("Задание уже завершено")

        return replace(
            self,
            status=status,
            finished_at=datetime.now(timezone.utc),
            error_code=error_code,
        )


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
    cancellation: Event | None = field(default=None, compare=False, repr=False)

    def check_cancelled(self) -> None:
        if self.cancellation is not None and self.cancellation.is_set():
            raise InterruptedError("Анализ остановлен")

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
