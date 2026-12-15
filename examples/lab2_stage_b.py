import json
import platform
from dataclasses import replace
from pathlib import Path
from statistics import mean

from onlineschool.analysis.analyzers import SimilarityAnalyzer
from onlineschool.analysis.comparison import compare_features, requires_review
from onlineschool.analysis.features import InvalidSourceError, extract_features
from onlineschool.analysis.index import InvertedIndex
from onlineschool.configuration import load_assignment
from onlineschool.domain import AnalysisContext, Submission
from onlineschool.evaluation.benchmark import run_benchmark
from onlineschool.evaluation.metrics import (
    LabeledScore, candidate_recall, evaluate, select_threshold,
)
from onlineschool.ingestion.mappers import to_domain
from onlineschool.ingestion.parser import parse_submission
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.similarity import (
    SimilaritySearchResult, SimilarityService,
)


def score_pair(result: SimilaritySearchResult | None, candidate_id: str) -> float | None:
    if result is None:
        return None

    for match in (*result.matches, *result.undefined, *result.errors):
        if match.candidate_id == candidate_id:
            return match.score

    # Все положительные совпадения получены без ограничения top-k.
    return 0.0


def evaluate_search(
    submissions: list[Submission],
    pairs: list[dict],
    context: AnalysisContext,
) -> tuple[list[LabeledScore], list[LabeledScore]]:
    repository = InMemorySubmissionRepository()
    for submission in submissions:
        repository.add(submission)

    searches: list[dict[str, SimilaritySearchResult | None]] = []
    for use_index in (False, True):
        service = SimilarityService(repository)
        results: dict[str, SimilaritySearchResult | None] = {}
        for submission in submissions:
            try:
                results[submission.submission_id] = service.compare(
                    submission, context, k=len(submissions), use_index=use_index,
                )
            except InvalidSourceError:
                results[submission.submission_id] = None
        searches.append(results)
        count = sum(r.comparison_count for r in results.values() if r is not None)
        print(f"use_index={use_index}: {count} сравнений")

    recalls: list[float] = []
    for submission_id, reference in searches[0].items():
        if reference is None:
            continue
        indexed = searches[1][submission_id]
        recall = candidate_recall(
            {m.candidate_id for m in reference.matches[:5]},
            {m.candidate_id for m in indexed.matches[:5]} if indexed is not None else set(),
        )
        if recall is not None:
            recalls.append(recall)
    print(f"Candidate Recall@5: {mean(recalls):.4f} ({len(recalls)} запросов)"
          if recalls else "Candidate Recall@5: неопределён")

    def labeled_scores(results: dict[str, SimilaritySearchResult | None]) -> list[LabeledScore]:
        return [
            (pair["derivation_relation"], score_pair(
                results[pair["submission_id"]], pair["candidate_id"],
            )) for pair in pairs
        ]

    return labeled_scores(searches[0]), labeled_scores(searches[1])


def main() -> None:
    data = Path(__file__).resolve().parents[1] / "data"
    context = AnalysisContext(assignment=load_assignment(data / "assignments.json"))
    with (data / "submissions.jsonl").open(encoding="utf-8") as file:
        submissions = {s.submission_id: s for s in (
            to_domain(parse_submission(line)) for line in file
        )}
    provenance = json.loads((data / "submission_provenance.json").read_text(encoding="utf-8"))
    pairs = json.loads((data / "labeled_pairs.json").read_text(encoding="utf-8"))

    print(f"Python {platform.python_version()}, {platform.platform()}, {platform.machine()}")
    print(f"Индекс: {InvertedIndex.version}, анализатор: {SimilarityAnalyzer.analyzer_version}")

    threshold = None
    for split in ("tuning", "evaluation"):
        print(f"\n{split}")
        subset = [submissions[row["submission_id"]] for row in provenance if row["split"] == split]
        labeled = [pair for pair in pairs if pair["split"] == split]
        brute, indexed = evaluate_search(subset, labeled, context)

        if split == "tuning":
            threshold = select_threshold(brute)
            context = replace(context, review_threshold=threshold)
            print(f"Порог: {threshold!r}")
        assert threshold is not None

        for method, scores in (("brute force", brute), ("index", indexed)):
            metrics = evaluate(scores, threshold)
            print(f"{method}: {metrics}; precision={metrics.precision:.4f}, "
                  f"recall={metrics.recall:.4f}, F1={metrics.f1:.4f}, "
                  f"undefined_rate={metrics.undefined_rate:.4f}")

        print("Ошибки и пары с общим шаблоном:")
        unfiltered = {}
        for pair, (actual, score) in zip(labeled, indexed, strict=True):
            predicted = requires_review(score, threshold)
            if predicted != actual or pair["template_only"]:
                print(pair["submission_id"], pair["candidate_id"],
                      f"score={score}, actual={actual}, review={predicted}, "
                      f"template_only={pair['template_only']}")

            if pair["template_only"]:
                left, right = pair["submission_id"], pair["candidate_id"]
                for key in (left, right):
                    if key not in unfiltered:
                        unfiltered[key] = extract_features(submissions[key].code, "")
                baseline = compare_features(left, right, unfiltered[left], unfiltered[right])
                print(f"  Без исключения шаблона: score={baseline.score}, "
                      f"review={requires_review(baseline.score, threshold)}")

    repository = InMemorySubmissionRepository()
    for submission in submissions.values():
        repository.add(submission)
    analyzer = SimilarityAnalyzer(SimilarityService(repository))
    report = analyzer.analyze(submissions["sub-001"], context)
    print(f"\nПример отчёта: {report.submission_id}, "
          f"review_required={report.review_required}, config_hash={report.config_hash}")

    run_benchmark(list(submissions.values()), context)


if __name__ == "__main__":
    main()
