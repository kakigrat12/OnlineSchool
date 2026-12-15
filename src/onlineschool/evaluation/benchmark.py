import cProfile
import pstats
import tracemalloc
from dataclasses import replace
from random import Random
from statistics import median
from time import perf_counter

from onlineschool.domain import AnalysisContext, Submission
from onlineschool.repository import InMemorySubmissionRepository
from onlineschool.services.similarity import SimilarityService


def _fresh_corpus(
    repository: InMemorySubmissionRepository,
    target: Submission,
) -> tuple[InMemorySubmissionRepository, Submission]:
    # Новый сервис сам по себе не сбрасывает хеши, сохранённые в сдачах.
    fresh = InMemorySubmissionRepository()
    query = replace(target)
    for submission in repository.get_by_assignment(target.assignment_id):
        fresh.add(query if submission is target else replace(submission))
    return fresh, query


def measure_search(
    repository: InMemorySubmissionRepository,
    target: Submission,
    context: AnalysisContext,
    use_index: bool,
) -> tuple[float, float]:
    cold_times: list[float] = []
    warm_times: list[float] = []
    cold_peaks: list[int] = []
    warm_peaks: list[int] = []

    for _ in range(3):
        corpus, query = _fresh_corpus(repository, target)
        start = perf_counter()
        service = SimilarityService(corpus)
        first = service.compare(query, context, use_index=use_index)
        cold_times.append(perf_counter() - start)

        start = perf_counter()
        second = service.compare(query, context, use_index=use_index)
        warm_times.append(perf_counter() - start)
        assert first == second
        comparison_count = first.comparison_count
        del service, first, second

        # Память измеряется отдельно от времени.
        corpus, query = _fresh_corpus(repository, target)
        tracemalloc.start()
        try:
            service = SimilarityService(corpus)
            service.compare(query, context, use_index=use_index)
            cold_peaks.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.reset_peak()
            service.compare(query, context, use_index=use_index)
            warm_peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
        del service

    cold, warm = median(cold_times), median(warm_times)
    method = "index" if use_index else "brute force"
    print(
        f"{method}: {comparison_count} сравнений; "
        f"cold {cold * 1000:.2f} мс, {median(cold_peaks) / 1024**2:.2f} MiB; "
        f"warm {warm * 1000:.2f} мс, {median(warm_peaks) / 1024**2:.2f} MiB"
    )
    return cold, warm


def run_benchmark(
    submissions: list[Submission],
    context: AnalysisContext,
    seed: int = 42,
) -> None:
    print(f"\nНагрузка: копии {len(submissions)} учебных работ, seed={seed}, "
          "k=5, 3 повтора. Репозиторий подготовлен заранее.")

    for size in (100, 1000, 5000):
        random = Random(seed)
        repository = InMemorySubmissionRepository()
        target = replace(submissions[0], submission_id="bench-0",
                         student_id="bench-student-0")
        repository.add(target)

        for number in range(1, size):
            repository.add(replace(
                random.choice(submissions),
                submission_id=f"bench-{number}",
                student_id=f"bench-student-{number}",
            ))

        print(f"\nРабот: {size}")
        brute = measure_search(repository, target, context, False)
        indexed = measure_search(repository, target, context, True)
        print(f"Ускорение: cold {brute[0] / indexed[0]:.3f}x, "
              f"warm {brute[1] / indexed[1]:.3f}x")

        if size == 1000:
            for use_index in (False, True):
                corpus, query = _fresh_corpus(repository, target)
                service = SimilarityService(corpus)
                with cProfile.Profile() as profile:
                    service.compare(query, context, use_index=use_index)
                print(f"\nПрофиль: use_index={use_index}, первые 8 функций")
                pstats.Stats(profile).sort_stats("cumulative").print_stats(8)
