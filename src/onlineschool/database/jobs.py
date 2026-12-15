from dataclasses import asdict
from datetime import datetime

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from onlineschool.database.models import AnalysisJobModel, AnalysisReportModel, SubmissionModel
from onlineschool.domain import AnalysisJob, AnalysisReport, Finding, JobStatus
from onlineschool.repository import JobRepository


_findings = TypeAdapter(tuple[Finding, ...])


class SqlJobRepository(JobRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def next_attempt(self, job: AnalysisJob) -> int:
        # Одновременные запросы с разными ключами нумеруем в рамках одной сдачи.
        await self._session.scalar(
            select(SubmissionModel.submission_id)
            .where(SubmissionModel.submission_id == job.submission_id)
            .with_for_update()
        )
        query = select(func.max(AnalysisJobModel.attempt_no)).where(
            AnalysisJobModel.submission_id == job.submission_id,
            AnalysisJobModel.submission_hash == job.submission_hash,
            AnalysisJobModel.analyzer_id == job.analyzer_id,
            AnalysisJobModel.config_hash == job.config_hash,
        )
        last = await self._session.scalar(query)
        return (last or 0) + 1

    async def add(self, job: AnalysisJob, idempotency_key: str) -> bool:
        if job.status != JobStatus.QUEUED:
            raise ValueError("Новое задание должно ожидать выполнения")

        query = (
            insert(AnalysisJobModel)
            .values(**asdict(job), idempotency_key=idempotency_key)
            .on_conflict_do_nothing(index_elements=[AnalysisJobModel.idempotency_key])
            .returning(AnalysisJobModel.job_id)
        )
        return await self._session.scalar(query) is not None

    async def get(self, job_id: str) -> AnalysisJob | None:
        model = await self._session.get(AnalysisJobModel, job_id)
        return self._to_domain(model) if model is not None else None

    async def get_by_key(self, key: str) -> AnalysisJob | None:
        query = select(AnalysisJobModel).where(AnalysisJobModel.idempotency_key == key)
        model = await self._session.scalar(query)
        return self._to_domain(model) if model is not None else None

    async def get_unfinished(self) -> list[AnalysisJob]:
        query = (
            select(AnalysisJobModel)
            .where(AnalysisJobModel.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
            .order_by(AnalysisJobModel.created_at, AnalysisJobModel.job_id)
        )
        models = await self._session.scalars(query)
        return [self._to_domain(model) for model in models]

    async def update(self, job: AnalysisJob, report: AnalysisReport | None = None) -> None:
        model = await self._session.get(
            AnalysisJobModel, job.job_id, with_for_update=True, populate_existing=True
        )
        if model is None:
            raise ValueError("Задание не найдено")
        if model.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            raise ValueError("Задание уже завершено")
        if (job.status == JobStatus.SUCCEEDED) != (report is not None):
            raise ValueError("Отчёт обязателен только для успешного задания")

        if report is not None:
            if (
                report.submission_id != model.submission_id
                or report.submission_hash != model.submission_hash
                or report.analyzer_id != model.analyzer_id
                or report.config_hash != model.config_hash
            ):
                raise ValueError("Отчёт не соответствует заданию")

            self._session.add(AnalysisReportModel(
                report_id=report.report_id,
                job_id=job.job_id,
                analyzer_version=report.analyzer_version,
                findings=_findings.dump_python(report.findings, mode="json"),
                created_at=datetime.fromisoformat(report.created_at),
                review_required=report.review_required,
            ))

        model.status = job.status
        model.started_at = job.started_at
        model.finished_at = job.finished_at
        model.error_code = job.error_code
        await self._session.flush()

    async def get_report(self, job_id: str) -> AnalysisReport | None:
        query = (
            select(AnalysisReportModel, AnalysisJobModel)
            .join(AnalysisJobModel)
            .where(AnalysisJobModel.job_id == job_id)
        )
        row = (await self._session.execute(query)).one_or_none()
        return self._to_report(*row) if row is not None else None

    async def get_reports(self, submission_id: str) -> list[AnalysisReport]:
        query = (
            select(AnalysisReportModel, AnalysisJobModel)
            .join(AnalysisJobModel)
            .where(AnalysisJobModel.submission_id == submission_id)
            .order_by(AnalysisReportModel.created_at, AnalysisReportModel.report_id)
        )
        rows = await self._session.execute(query)
        return [self._to_report(report, job) for report, job in rows]

    @staticmethod
    def _to_report(report: AnalysisReportModel, job: AnalysisJobModel) -> AnalysisReport:
        return AnalysisReport(
            report_id=report.report_id,
            submission_id=job.submission_id,
            submission_hash=job.submission_hash,
            analyzer_id=job.analyzer_id,
            analyzer_version=report.analyzer_version,
            config_hash=job.config_hash,
            findings=_findings.validate_python(report.findings),
            created_at=report.created_at.isoformat(),
            review_required=report.review_required,
        )

    @staticmethod
    def _to_domain(model: AnalysisJobModel) -> AnalysisJob:
        return AnalysisJob(
            job_id=model.job_id,
            submission_id=model.submission_id,
            submission_hash=model.submission_hash,
            analyzer_id=model.analyzer_id,
            config_hash=model.config_hash,
            status=model.status,
            attempt_no=model.attempt_no,
            created_at=model.created_at,
            started_at=model.started_at,
            finished_at=model.finished_at,
            error_code=model.error_code,
        )
