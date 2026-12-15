import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport, JobStatus
from onlineschool.errors import (
    AnalysisError, IdempotencyConflictError, JobNotFoundError, QueueFullError,
)
from onlineschool.repository import JobTransaction
from onlineschool.services.analysis import AnalysisService


logger = logging.getLogger(__name__)


class JobExecutor:
    def __init__(
        self,
        analysis_service: AnalysisService,
        transaction: JobTransaction,
        concurrency_limit: int,
        queue_limit: int,
        timeout_seconds: float,
        load_candidates: Callable[[str], Awaitable[None]] | None = None,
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
        self._transaction = transaction
        self._load_candidates = load_candidates
        self._state_lock = asyncio.Lock()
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

    async def enqueue(
        self, job: AnalysisJob, context: AnalysisContext, idempotency_key: str
    ) -> AnalysisJob:
        if not idempotency_key.strip():
            raise ValueError("Ключ идемпотентности не может быть пустым")
        if job.config_hash != context.config_hash:
            raise ValueError("Конфигурация не соответствует заданию")

        async with self._state_lock:
            if self._closed or not self._workers:
                raise RuntimeError("Исполнитель не запущен")
            async with self._transaction() as jobs:
                existing = await jobs.get_by_key(idempotency_key)
                if existing is None:
                    if self._queue.full():
                        raise QueueFullError("Очередь заданий заполнена")
                    job = replace(job, attempt_no=await jobs.next_attempt(job))
                    if not await jobs.add(job, idempotency_key):
                        # Другой исполнитель успел сохранить этот ключ.
                        existing = await jobs.get_by_key(idempotency_key)
                        if existing is None:
                            raise RuntimeError("Не найдено задание с занятым ключом")

                if existing is not None:
                    if not existing.matches_request(job):
                        raise IdempotencyConflictError("Ключ занят другим запросом")
                    return existing

            self._queue.put_nowait((job.job_id, context))
            return job

    async def restore(self, job: AnalysisJob, context: AnalysisContext) -> None:
        if self._closed or not self._workers:
            raise RuntimeError("Исполнитель не запущен")
        if job.status != JobStatus.QUEUED or job.config_hash != context.config_hash:
            raise ValueError("Невозможно восстановить задание с этим контекстом")

        # Задание уже принято и сохранено. Ждём места без блокировки воркеров.
        await self._queue.put((job.job_id, context))

    async def join(self) -> None:
        await self._queue.join()

    async def cancel(self, job_id: str) -> None:
        async with self._state_lock:
            async with self._transaction() as jobs:
                job = await jobs.get(job_id)
                if job is None:
                    raise JobNotFoundError("Задание не найдено")
                await jobs.update(job.finish(JobStatus.CANCELLED))

            if job_id in self._cancellations:
                self._cancellations[job_id].set()

    async def stop(self) -> None:
        async with self._state_lock:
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
                async with self._state_lock:
                    async with self._transaction() as jobs:
                        job = await jobs.get(job_id)
                        if job is None or job.status != JobStatus.QUEUED:
                            continue
                        job = job.start()
                        await jobs.update(job)
                    self._cancellations[job_id] = Event()

                await self._execute(job, context)
            except Exception:
                logger.exception("Ошибка обработки задания %s", job_id)
            finally:
                self._cancellations.pop(job_id, None)
                self._queue.task_done()

    async def _finish(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        async with self._state_lock:
            if self._cancellations[job.job_id].is_set():
                return
            if job.status == JobStatus.TIMED_OUT:
                self._cancellations[job.job_id].set()
            async with self._transaction() as jobs:
                await jobs.update(job, report)

    async def _execute(self, job: AnalysisJob, context: AnalysisContext) -> None:
        cancellation = self._cancellations[job.job_id]
        context = replace(context, cancellation=cancellation)
        analysis = asyncio.create_task(self._run_analysis(job, context))
        try:
            done, _ = await asyncio.wait({analysis}, timeout=self._timeout_seconds)
            if not done:
                await self._finish(job.finish(JobStatus.TIMED_OUT))
                return

            report = analysis.result()
            await self._finish(job.finish(JobStatus.SUCCEEDED), report)
        except asyncio.CancelledError:
            if not cancellation.is_set():
                await self.cancel(job.job_id)
            raise
        except AnalysisError as exc:
            await self._finish(job.finish(JobStatus.FAILED, exc.code))
        except Exception:
            logger.exception("Ошибка выполнения задания %s", job.job_id)
            await self._finish(job.finish(JobStatus.FAILED, "execution_error"))
        finally:
            if not analysis.done() or cancellation.is_set():
                # Поток должен освободиться до получения следующего задания.
                cancellation.set()
                await asyncio.gather(analysis, return_exceptions=True)

    async def _run_analysis(
        self,
        job: AnalysisJob,
        context: AnalysisContext,
    ) -> AnalysisReport:
        if self._load_candidates is not None and job.analyzer_id == "similarity":
            await self._load_candidates(context.assignment.assignment_id)
        context.check_cancelled()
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
