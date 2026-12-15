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
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService
from onlineschool.services.analysis import AnalysisService
from onlineschool.services.similarity import SimilarityService
from onlineschool.ingestion.sources import SubmissionSource, JSONLSource


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["jsonl"]
    path: str


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    repository: Literal["memory"]
    source: SourceConfig
    analyzers: list[str] = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class Application:
    adapter: SubmissionTestAdapter
    analysis_service: AnalysisService
    source: SubmissionSource
    analyzer_ids: tuple[str, ...]


def load_assignment(path: Path) -> Assignment:
    raw = json.loads(path.read_text(encoding="utf-8"))[0]
    return Assignment(
        assignment_id=raw["assignment_id"],
        allowed_template=raw["allowed_template"],
        requirements=tuple(raw["requirements"]),
    )


def build_application(config_path: Path) -> Application:
    config = AppConfig.model_validate_json(
        config_path.read_text(encoding="utf-8")
    )

    repository = InMemorySubmissionRepository()

    factories = {
        "length": LengthAnalyzer,
        "template": TemplateAnalyzer,
        "similarity": lambda: SimilarityAnalyzer(
            SimilarityService(repository)
        ),
    }

    unknown = set(config.analyzers) - factories.keys()

    if unknown:
        raise ValueError(f"Неизвестные анализаторы: {unknown}")

    if len(config.analyzers) != len(set(config.analyzers)):
        raise ValueError("Повторяющиеся анализаторы")

    source_path = config_path.parent / config.source.path

    if not source_path.is_file():
        raise ValueError(f"Файл не найден: {source_path}")

    analyzers = {key: factories[key]() for key in config.analyzers}

    return Application(
        adapter=SubmissionTestAdapter(SubmissionService(repository)),
        analysis_service=AnalysisService(repository, analyzers),
        source=JSONLSource(source_path),
        analyzer_ids=tuple(config.analyzers),
    )
