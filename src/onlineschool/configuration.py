import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from onlineschool.domain import Assignment
from onlineschool.ingestion.adapter import SubmissionTestAdapter
from onlineschool.analysis.analyzers import (
    LengthAnalyzer,
    SimilarityAnalyzer,
    TemplateAnalyzer,
)
from onlineschool.execution import JobExecutor
from onlineschool.repository import InMemoryJobRepository, InMemorySubmissionRepository
from onlineschool.services.jobs import JobService
from onlineschool.services.submission import SubmissionService
from onlineschool.services.analysis import AnalysisService
from onlineschool.services.similarity import SimilarityService
from onlineschool.ingestion.sources import SubmissionSource, JSONLSource


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["jsonl"]
    path: str


class AnalysisConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    analyzers: list[str] = Field(min_length=1)
    concurrency_limit: int = 3
    queue_limit: int = 20
    timeout_seconds: float = 10.0


class AppConfig(AnalysisConfig):
    repository: Literal["memory"]
    source: SourceConfig


@dataclass(frozen=True, slots=True)
class Application:
    adapter: SubmissionTestAdapter
    analysis_service: AnalysisService
    job_service: JobService
    executor: JobExecutor
    source: SubmissionSource
    analyzer_ids: tuple[str, ...]


def load_assignments(path: Path) -> list[Assignment]:
    return [
        Assignment(
            assignment_id=raw["assignment_id"],
            allowed_template=raw["allowed_template"],
            requirements=tuple(raw["requirements"]),
        )
        for raw in json.loads(path.read_text(encoding="utf-8"))
    ]


def load_assignment(path: Path) -> Assignment:
    return load_assignments(path)[0]


def build_analysis_service(
    repository: InMemorySubmissionRepository, analyzer_ids: list[str]
) -> AnalysisService:
    factories = {
        "length": LengthAnalyzer,
        "template": TemplateAnalyzer,
        "similarity": lambda: SimilarityAnalyzer(
            SimilarityService(repository)
        ),
    }

    unknown = set(analyzer_ids) - factories.keys()

    if unknown:
        raise ValueError(f"Неизвестные анализаторы: {unknown}")

    if len(analyzer_ids) != len(set(analyzer_ids)):
        raise ValueError("Повторяющиеся анализаторы")

    analyzers = {key: factories[key]() for key in analyzer_ids}
    return AnalysisService(repository, analyzers)


def build_application(config_path: Path) -> Application:
    config = AppConfig.model_validate_json(
        config_path.read_text(encoding="utf-8")
    )

    repository = InMemorySubmissionRepository()

    analysis_service = build_analysis_service(repository, config.analyzers)

    source_path = config_path.parent / config.source.path

    if not source_path.is_file():
        raise ValueError(f"Файл не найден: {source_path}")

    jobs = InMemoryJobRepository()
    executor = JobExecutor(
        analysis_service,
        jobs.transaction,
        config.concurrency_limit,
        config.queue_limit,
        config.timeout_seconds,
    )

    return Application(
        adapter=SubmissionTestAdapter(SubmissionService(repository)),
        analysis_service=analysis_service,
        job_service=JobService(analysis_service, jobs.transaction, executor),
        executor=executor,
        source=JSONLSource(source_path),
        analyzer_ids=tuple(config.analyzers),
    )
