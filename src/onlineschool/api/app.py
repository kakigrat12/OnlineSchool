import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import create_async_engine

from onlineschool.api.auth import load_principals
from onlineschool.api.routes import router
from onlineschool.configuration import AnalysisConfig, load_assignments
from onlineschool.database.backend import postgres_jobs
from onlineschool.database.session import create_session_factory
from onlineschool.domain import AnalysisContext
from onlineschool.errors import (
    AnalysisError,
    IdempotencyConflictError,
    JobNotFoundError,
    JobStateError,
    QueueFullError,
    SubmissionError,
)


ROOT = Path(__file__).resolve().parents[3]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.principals = load_principals(ROOT / "auth.local.json")
    config = AnalysisConfig.model_validate_json(
        (ROOT / "config.api.json").read_text(encoding="utf-8")
    )
    assignments = load_assignments(ROOT / "data/assignments.json")
    contexts = {item.assignment_id: AnalysisContext(item) for item in assignments}
    engine = create_async_engine(os.environ["DATABASE_URL"])
    try:
        sessions = create_session_factory(engine)
        async with postgres_jobs(config, sessions, contexts.values()) as (jobs, _):
            app.state.jobs = jobs
            app.state.sessions = sessions
            app.state.contexts = contexts
            yield
    finally:
        await engine.dispose()


app = FastAPI(title="OnlineSchool", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(SubmissionError)
@app.exception_handler(JobStateError)
@app.exception_handler(IdempotencyConflictError)
async def conflict(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(JobNotFoundError)
async def job_not_found(request: Request, exc: JobNotFoundError) -> JSONResponse:
    return JSONResponse({"detail": "Объект не найден"}, status_code=404)


@app.exception_handler(AnalysisError)
async def analysis_error(request: Request, exc: AnalysisError) -> JSONResponse:
    status = 404 if exc.code == "submission_not_found" else 422
    return JSONResponse({"detail": exc.message}, status_code=status)


@app.exception_handler(QueueFullError)
async def queue_full(request: Request, exc: QueueFullError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=503)
