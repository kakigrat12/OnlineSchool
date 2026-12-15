import asyncio
from pathlib import Path
from statistics import median
from time import perf_counter

from onlineschool.configuration import build_application, load_assignment
from onlineschool.domain import AnalysisContext, JobStatus
from onlineschool.errors import AnalysisError
from onlineschool.execution import JobExecutor
from onlineschool.repository import InMemoryJobRepository
from onlineschool.services.jobs import JobService


ROOT = Path(__file__).resolve().parents[1]
BATCH_SIZE = 20
REPEATS = 7


async def measure(workers: int) -> tuple[float, int]:
    app = build_application(ROOT / "config.json")
    imported = app.adapter.import_source(app.source)
    ids = imported["accepted"][:BATCH_SIZE]
    if imported["errors"] or len(ids) != BATCH_SIZE:
        raise ValueError("Не удалось загрузить набор работ")
    context = AnalysisContext(load_assignment(ROOT / "data/assignments.json"))

    if not workers:
        errors = 0
        start = perf_counter()
        for submission_id in ids:
            try:
                app.analysis_service.analyze(submission_id, "similarity", context)
            except AnalysisError:
                errors += 1
        return perf_counter() - start, errors

    jobs = InMemoryJobRepository()
    executor = JobExecutor(app.analysis_service, jobs.transaction, workers, BATCH_SIZE, 10)
    service = JobService(app.analysis_service, jobs.transaction, executor)
    await executor.start()
    try:
        start = perf_counter()
        batch = [await service.submit(sid, "similarity", context) for sid in ids]
        await executor.join()
        elapsed = perf_counter() - start
        results = [await service.get(job.job_id) for job in batch]
        errors = sum(job.status != JobStatus.SUCCEEDED for job in results)
        return elapsed, errors
    finally:
        await executor.stop()


async def main() -> None:
    print(f"similarity, заданий: {BATCH_SIZE}, повторов: {REPEATS}")
    for workers in (0, 1, 3):
        mode = f"Потоков: {workers}" if workers else "Последовательно"
        runs = [await measure(workers) for _ in range(REPEATS)]
        elapsed = median(seconds for seconds, _ in runs)
        errors = sum(count for _, count in runs)
        print(
            f"{mode}: {elapsed * 1000:.2f} мс, "
            f"{BATCH_SIZE / elapsed:.1f} заданий/с, "
            f"ошибок за все повторы: {errors}"
        )


if __name__ == "__main__":
    asyncio.run(main())
