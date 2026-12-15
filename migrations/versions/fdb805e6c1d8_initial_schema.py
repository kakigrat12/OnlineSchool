"""Initial schema

Revision ID: fdb805e6c1d8
Create Date: 2026-12-15 21:20:34.373993

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'fdb805e6c1d8'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'submissions',
        sa.Column('submission_id', sa.String(), nullable=False),
        sa.Column('student_id', sa.String(), nullable=False),
        sa.Column('assignment_id', sa.String(), nullable=False),
        sa.Column('content_hash', sa.String(), nullable=False),
        sa.Column('schema_version', sa.Integer(), nullable=False),
        sa.Column('submitted_at', sa.String(), nullable=False),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('code', sa.String(), nullable=False),
        sa.Column('template_id', sa.String(), nullable=True),
        sa.Column('ai_declaration', postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint('submission_id')
    )
    op.create_index('ix_submissions_assignment_id', 'submissions', ['assignment_id'])

    op.create_table(
        'analysis_jobs',
        sa.Column('job_id', sa.String(), nullable=False),
        sa.Column('submission_id', sa.String(), nullable=False),
        sa.Column('submission_hash', sa.String(), nullable=False),
        sa.Column('analyzer_id', sa.String(), nullable=False),
        sa.Column('config_hash', sa.String(), nullable=False),
        sa.Column('idempotency_key', sa.String(), nullable=False),
        sa.Column(
            'status',
            sa.Enum(
                'queued', 'running', 'succeeded', 'failed', 'cancelled', 'timed_out',
                name='jobstatus', native_enum=False, create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column('attempt_no', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_code', sa.String(), nullable=True),
        sa.CheckConstraint('attempt_no > 0', name='positive_attempt_no'),
        sa.ForeignKeyConstraint(['submission_id'], ['submissions.submission_id']),
        sa.PrimaryKeyConstraint('job_id'),
        sa.UniqueConstraint('idempotency_key')
    )
    op.create_index('ix_analysis_jobs_submission_id', 'analysis_jobs', ['submission_id'])

    op.create_table(
        'analysis_reports',
        sa.Column('report_id', sa.String(), nullable=False),
        sa.Column('job_id', sa.String(), nullable=False),
        sa.Column('analyzer_version', sa.String(), nullable=False),
        sa.Column('findings', postgresql.JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('review_required', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['analysis_jobs.job_id']),
        sa.PrimaryKeyConstraint('report_id'),
        sa.UniqueConstraint('job_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('analysis_reports')
    op.drop_index('ix_analysis_jobs_submission_id', table_name='analysis_jobs')
    op.drop_table('analysis_jobs')
    op.drop_index('ix_submissions_assignment_id', table_name='submissions')
    op.drop_table('submissions')
