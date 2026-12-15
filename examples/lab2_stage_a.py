import json
import platform
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median
from time import perf_counter

from onlineschool.configuration import build_application
from onlineschool.domain import AnalysisContext, Assignment, Submission
from onlineschool.ingestion.mappers import to_domain
from onlineschool.ingestion.parser import parse_submission
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.similarity import SimilarityService


def measure_search(
    base: Submission,
    context: AnalysisContext,
    size: int,
) -> None:
    repository = InMemorySubmissionRepository()
    for index in range(size):
        repository.add(replace(
            base,
            submission_id=f"bench-{index}",
            student_id=f"bench-student-{index}",
            code=(
                f"{context.assignment.allowed_template}\n"
                "def solve(values):\n"
                f"    return sum(x * x for x in values if x >= {index})\n"
            ),
        ))

    target = repository.get("bench-0")
    assert target is not None
    times: list[float] = []

    for _ in range(3):
        service = SimilarityService(repository)
        start = perf_counter()
        result = service.compare(target, context)
        times.append(perf_counter() - start)

    print(
        f"{size}: {result.comparison_count} сравнений, "
        f"{median(times) * 1000:.2f} мс"
    )


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    app = build_application(root / "config.json")
    raw = json.loads(
        (root / "data/assignments.json").read_text(encoding="utf-8")
    )[0]
    context = AnalysisContext(assignment=Assignment(
        assignment_id=raw["assignment_id"],
        allowed_template=raw["allowed_template"],
        requirements=tuple(raw["requirements"]),
    ))

    imported = app.adapter.import_source(app.source)
    print(imported)

    output = root / "docs/lab2-stage-a-reports.jsonl"
    with output.open("w", encoding="utf-8") as file:
        for submission_id in imported["accepted"]:
            report = app.analysis_service.analyze(
                submission_id, "similarity", context,
            )
            file.write(json.dumps(asdict(report), ensure_ascii=False) + "\n")

    print(f"Отчёты сохранены: {output.name}")
    with (root / "data/submissions.jsonl").open(encoding="utf-8") as file:
        base = to_domain(parse_submission(next(file)))

    print(f"Python {platform.python_version()}, {platform.platform()}")
    for size in (100, 1000, 5000):
        measure_search(base, context, size)


if __name__ == "__main__":
    main()
