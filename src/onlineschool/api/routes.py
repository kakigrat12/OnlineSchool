from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from onlineschool.api.auth import CurrentUser
from onlineschool.api.schemas import AnalysisRequest, student_report
from onlineschool.database.jobs import SqlJobRepository
from onlineschool.database.submissions import SqlSubmissionRepository
from onlineschool.domain import AnalysisContext, AnalysisJob, AnalysisReport, Submission
from onlineschool.ingestion.mappers import to_domain
from onlineschool.ingestion.schemas import SubmissionInput
from onlineschool.services.jobs import JobService
from onlineschool.services.submission import Acceptance, check_submission


router = APIRouter()


async def get_job_service(request: Request) -> JobService:
    return request.app.state.jobs


Jobs = Annotated[JobService, Depends(get_job_service)]


async def get_submission(
    submission_id: str, request: Request, user: CurrentUser
) -> Submission:
    async with request.app.state.sessions() as session:
        submission = await SqlSubmissionRepository(session).get(submission_id)
    if submission is None or not user.can_access(submission):
        raise HTTPException(404, "Объект не найден")
    return submission


async def get_accessible_job(
    job_id: str, jobs: Jobs, request: Request, user: CurrentUser
) -> AnalysisJob:
    job = await jobs.get(job_id)
    await get_submission(job.submission_id, request, user)
    return job


def get_context(request: Request, assignment_id: str) -> AnalysisContext:
    context = request.app.state.contexts.get(assignment_id)
    if context is None:
        raise HTTPException(404, "Задание не найдено")
    return context


StoredSubmission = Annotated[Submission, Depends(get_submission)]
StoredJob = Annotated[AnalysisJob, Depends(get_accessible_job)]


@router.post("/submissions", status_code=201)
async def submit_work(
    payload: SubmissionInput, request: Request, response: Response, user: CurrentUser
) -> Acceptance:
    if user.role != "student" or user.user_id != payload.student_id:
        raise HTTPException(403, "Можно отправить только свою работу")
    get_context(request, payload.assignment_id)
    submission = to_domain(payload)
    async with request.app.state.sessions.begin() as session:
        repository = SqlSubmissionRepository(session)
        if await repository.add(submission):
            return check_submission(submission, None)

        existing = await repository.get(submission.submission_id)
        if existing is None or not user.can_access(existing):
            raise HTTPException(404, "Объект не найден")
        response.status_code = 200
        return check_submission(submission, existing)


@router.post("/submissions/{submission_id}/analysis", status_code=202)
async def submit_analysis(
    submission: StoredSubmission, payload: AnalysisRequest, jobs: Jobs, request: Request
) -> AnalysisJob:
    context = get_context(request, submission.assignment_id)
    return await jobs.submit(
        submission.submission_id, payload.analyzer_id, context, payload.idempotency_key
    )


@router.get("/jobs/{job_id}")
async def get_job(job: StoredJob) -> AnalysisJob:
    return job


@router.get("/submissions/{submission_id}/reports")
async def get_reports(
    submission: StoredSubmission, request: Request, user: CurrentUser
) -> list[AnalysisReport]:
    async with request.app.state.sessions() as session:
        reports = await SqlJobRepository(session).get_reports(submission.submission_id)
    if user.role == "student":
        return [student_report(report) for report in reports]
    return reports


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job: StoredJob, jobs: Jobs) -> AnalysisJob:
    await jobs.cancel(job.job_id)
    return await jobs.get(job.job_id)
