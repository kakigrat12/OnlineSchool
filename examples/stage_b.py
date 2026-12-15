from pathlib import Path

from onlineschool.configuration import build_application, load_assignment
from onlineschool.domain import AnalysisContext


def main() -> None:
    root_dir = Path(__file__).resolve().parent.parent

    app = build_application(root_dir / "config.json")

    assignment = load_assignment(root_dir / "data/assignments.json")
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
