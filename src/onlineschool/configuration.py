from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from onlineschool.adapter import SubmissionTestAdapter
from onlineschool.analyzers import LengthAnalyzer, TemplateAnalyzer
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService
from onlineschool.services.analysis import AnalysisService
from onlineschool.sources import SubmissionSource, JSONLSource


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


def build_application(config_path: Path) -> Application:
    config = AppConfig.model_validate_json(
        config_path.read_text(encoding="utf-8")
    )

    factories = {
        "length": LengthAnalyzer,
        "template": TemplateAnalyzer,
    }

    unknown = set(config.analyzers) - factories.keys()

    if unknown:
        raise ValueError(f"Неизвестные анализаторы: {unknown}")

    if len(config.analyzers) != len(set(config.analyzers)):
        raise ValueError("Повторяющиеся анализаторы")

    source_path = config_path.parent / config.source.path

    if not source_path.is_file():
        raise ValueError(f"Файл не найден: {source_path}")

    repository = InMemorySubmissionRepository()
    analyzers = {key: factories[key]() for key in config.analyzers}

    return Application(
        adapter=SubmissionTestAdapter(SubmissionService(repository)),
        analysis_service=AnalysisService(repository, analyzers),
        source=JSONLSource(source_path),
        analyzer_ids=tuple(config.analyzers),
    )