import json
from pathlib import Path

from onlineschool.configuration import build_application
from onlineschool.domain import Assignment, AnalysisContext


def main() -> None:
    root_dir = Path(__file__).resolve().parent.parent

    app = build_application(root_dir / "config.json")

    with (root_dir / "data/assignments.json").open(encoding="utf-8") as file:
        assignments = json.load(file)

    raw = assignments[0]

    assignment = Assignment(
        assignment_id=raw["assignment_id"],
        allowed_template=raw["allowed_template"],
        requirements=tuple(raw["requirements"]),
    )

    context = AnalysisContext(assignment=assignment)

    import_result = app.adapter.import_source(app.source)
    print(import_result)

    for submission_id in import_result["accepted"]:
        for analyzer_id in app.analyzer_ids:
            report = app.analysis_service.analyze(
                submission_id,
                analyzer_id,
                context,
            )
            print(report)


if __name__ == "__main__":
    main()