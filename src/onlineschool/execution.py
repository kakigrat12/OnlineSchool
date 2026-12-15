import asyncio
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport, JobStatus
from onlineschool.errors import AnalysisError, QueueFullError
from onlineschool.repository import JobRepository
from onlineschool.services.analysis import AnalysisService


logger = logging.getLogger(__name__)


class JobExecutor:
    def __init__(
        self,
        analysis_service: AnalysisService,
        repository: JobRepository,
        concurrency_limit: int,
        queue_limit: int,
        timeout_seconds: float,
    ) -> None:
        for limit in (concurrency_limit, queue_limit):
            if type(limit) is not int or limit < 1:
                raise ValueError("Лимиты должны быть положительными целыми числами")
        if (
            type(timeout_seconds) not in (int, float)
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("Тайм-аут должен быть положительным и конечным")

        self._analysis_service = analysis_service
        self._repository = repository
        self._concurrency_limit = concurrency_limit
        self._timeout_seconds = timeout_seconds
        self._queue: asyncio.Queue[tuple[str, AnalysisContext]] = asyncio.Queue(
            maxsize=queue_limit
        )
        self._workers: list[asyncio.Task[None]] = []
        self._cancellations: dict[str, Event] = {}
        self._closed = False
        self._pool = ThreadPoolExecutor(max_workers=concurrency_limit)

    async def start(self) -> None:
        if self._closed:
            raise RuntimeError("Исполнитель остановлен")
        if self._workers:
            raise RuntimeError("Исполнитель уже запущен")

        self._workers = [
            asyncio.create_task(self._worker())
            for _ in range(self._concurrency_limit)
        ]

    def enqueue(self, job: AnalysisJob, context: AnalysisContext) -> None:
        if self._closed or not self._workers:
            raise RuntimeError("Исполнитель не запущен")
        if job.status != JobStatus.QUEUED:
            raise ValueError("Задание не ожидает выполнения")
        if job.config_hash != context.config_hash:
            raise ValueError("Конфигурация не соответствует заданию")
        if self._queue.full():
            raise QueueFullError("Очередь заданий заполнена")

        self._repository.add(job)
        self._queue.put_nowait((job.job_id, context))

    async def join(self) -> None:
        await self._queue.join()

    def cancel(self, job_id: str) -> None:
        job = self._repository.get(job_id)
        if job is None:
            raise ValueError("Задание не найдено")

        self._repository.update(job.finish(JobStatus.CANCELLED))
        if job.status == JobStatus.RUNNING:
            self._cancellations[job_id].set()

    async def stop(self) -> None:
        self._closed = True
        await self.join()
        for worker in self._workers:
            worker.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        self._pool.shutdown()

    async def _worker(self) -> None:
        while True:
            job_id, context = await self._queue.get()
            try:
                job = self._repository.get(job_id)
                if job is not None and job.status == JobStatus.QUEUED:
                    await self._execute(job, context)
            finally:
                self._queue.task_done()

    async def _execute(self, job: AnalysisJob, context: AnalysisContext) -> None:
        job = job.start()
        self._repository.update(job)
        cancellation = Event()
        self._cancellations[job.job_id] = cancellation
        context = replace(context, cancellation=cancellation)

        def on_timeout() -> None:
            if not cancellation.is_set():
                cancellation.set()
                self._repository.update(job.finish(JobStatus.TIMED_OUT))

        # Таймер меняет статус, но воркер ждёт выхода анализатора из потока.
        timer = asyncio.get_running_loop().call_later(self._timeout_seconds, on_timeout)

        report = None
        try:
            report = await self._run_analysis(job, context)
        except asyncio.CancelledError:
            if not cancellation.is_set():
                self.cancel(job.job_id)
            raise
        except AnalysisError as exc:
            result = job.finish(JobStatus.FAILED, exc.code)
        except Exception:
            logger.exception("Ошибка выполнения задания %s", job.job_id)
            result = job.finish(JobStatus.FAILED, "execution_error")
        else:
            result = job.finish(JobStatus.SUCCEEDED)
        finally:
            timer.cancel()
            del self._cancellations[job.job_id]

        if not cancellation.is_set():
            self._repository.update(result, report)

    async def _run_analysis(
        self,
        job: AnalysisJob,
        context: AnalysisContext,
    ) -> AnalysisReport:
        loop = asyncio.get_running_loop()
        report = await loop.run_in_executor(
            self._pool,
            self._analysis_service.analyze,
            job.submission_id,
            job.analyzer_id,
            context,
        )
        if report.submission_hash != job.submission_hash:
            raise AnalysisError("submission_mismatch", "Версия сдачи изменилась")
        return report
