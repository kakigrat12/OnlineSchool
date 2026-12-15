from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from onlineschool.database.models import SubmissionModel
from onlineschool.domain import Submission
from onlineschool.ingestion.mappers import to_domain
from onlineschool.ingestion.schemas import SubmissionInput


class SqlSubmissionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, submission: Submission) -> None:
        model = SubmissionModel(**asdict(submission), content_hash=submission.content_hash)
        self._session.add(model)
        await self._session.flush()

    async def get(self, submission_id: str) -> Submission | None:
        model = await self._session.get(SubmissionModel, submission_id)
        return self._to_domain(model) if model is not None else None

    async def get_by_assignment(self, assignment_id: str) -> list[Submission]:
        query = (
            select(SubmissionModel)
            .where(SubmissionModel.assignment_id == assignment_id)
            .order_by(SubmissionModel.submission_id)
        )
        models = await self._session.scalars(query)
        return [self._to_domain(model) for model in models]

    @staticmethod
    def _to_domain(model: SubmissionModel) -> Submission:
        source = SubmissionInput.model_validate(model, from_attributes=True)
        return to_domain(source)
