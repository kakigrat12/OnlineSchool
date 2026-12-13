from pathlib import Path
import json
from onlineschool.domain import Assignment, AnalysisContext
from onlineschool.adapter import SubmissionTestAdapter
from onlineschool.analyzers import LengthAnalyzer, TemplateAnalyzer
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.submission import SubmissionService
from onlineschool.services.analysis import AnalysisService
from onlineschool.sources import JSONLSource


def main() -> None:
    data_dir = Path(__file__).resolve().parent.parent / "data"

    repository = InMemorySubmissionRepository()

    submission_service = SubmissionService(repository)
    adapter = SubmissionTestAdapter(submission_service)

    analyzers = {
        "length": LengthAnalyzer(),
        "template": TemplateAnalyzer(),
    }

    analysis_service = AnalysisService(repository, analyzers)

    source = JSONLSource(data_dir / "submissions.jsonl")
    import_result = adapter.import_source(source)
    print(import_result)

    with (data_dir / "assignments.json").open(encoding="utf-8") as file:
        assignments = json.load(file)

    raw = assignments[0]

    assignment = Assignment(
        assignment_id=raw["assignment_id"],
        allowed_template=raw["allowed_template"],
        requirements=tuple(raw["requirements"]),
    )

    context = AnalysisContext(assignment=assignment)

    for submission_id in import_result["accepted"]:
        for analyzer_id in analyzers:
            report = analysis_service.analyze(
                submission_id,
                analyzer_id,
                context,
            )
            print(report)


if __name__ == "__main__":
    main()