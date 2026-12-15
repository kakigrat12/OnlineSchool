from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from onlineschool.domain import JobStatus


class Base(DeclarativeBase):
    pass


class SubmissionModel(Base):
    __tablename__ = "submissions"

    submission_id: Mapped[str] = mapped_column(primary_key=True)
    student_id: Mapped[str]
    assignment_id: Mapped[str] = mapped_column(index=True)
    content_hash: Mapped[str]
    schema_version: Mapped[int]
    # Исходное представление даты участвует в хеше сдачи.
    submitted_at: Mapped[str]
    text: Mapped[str]
    code: Mapped[str]
    template_id: Mapped[str | None]
    ai_declaration: Mapped[dict] = mapped_column(JSONB)


class AnalysisJobModel(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (
        CheckConstraint("attempt_no > 0", name="positive_attempt_no"),
    )

    job_id: Mapped[str] = mapped_column(primary_key=True)
    submission_id: Mapped[str] = mapped_column(
        ForeignKey("submissions.submission_id"), index=True
    )
    submission_hash: Mapped[str]
    analyzer_id: Mapped[str]
    config_hash: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            values_callable=lambda statuses: [status.value for status in statuses],
            native_enum=False,
            create_constraint=True,
        )
    )
    attempt_no: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None]


class AnalysisReportModel(Base):
    __tablename__ = "analysis_reports"

    report_id: Mapped[str] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_jobs.job_id"), unique=True
    )
    analyzer_version: Mapped[str]
    findings: Mapped[list[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    review_required: Mapped[bool]
