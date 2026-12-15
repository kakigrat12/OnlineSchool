import asyncio
from secrets import token_urlsafe

import pytest
from httpx import ASGITransport, AsyncClient

from onlineschool.api import app as api
from onlineschool.api.auth import Principal


pytestmark = pytest.mark.anyio
ANALYSIS = "/submissions/sub-001/analysis"
REPORTS = "/submissions/sub-001/reports"
REQUEST = {"analyzer_id": "length", "idempotency_key": "first"}


@pytest.fixture
def users():
    return {
        token_urlsafe(): user for user in (
            Principal(user_id="student-001", role="student"),
            Principal(user_id="student-002", role="student"),
            Principal(user_id="teacher-001", role="teacher", assignment_ids=("assignment-01",)),
            Principal(user_id="teacher-002", role="teacher", assignment_ids=("assignment-02",)),
        )
    }


@pytest.fixture
def headers(users):
    return {
        user.user_id: {"Authorization": f"Bearer {token}"}
        for token, user in users.items()
    }


@pytest.fixture
async def client(engine, users, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "test")
    monkeypatch.setattr(api, "create_async_engine", lambda url: engine)
    monkeypatch.setattr(api, "load_principals", lambda path: users)
    async with api.app.router.lifespan_context(api.app):
        transport = ASGITransport(app=api.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture
async def submitted(client, headers, submission_input):
    client.headers.update(headers["student-001"])
    response = await client.post("/submissions", json=submission_input.model_dump())
    assert response.status_code == 201
    return client


async def run_analysis(client):
    response = await client.post(ANALYSIS, json=REQUEST)
    assert response.status_code == 202
    path = "/jobs/" + response.json()["job_id"]
    async with asyncio.timeout(5):
        while True:
            result = await client.get(path)
            assert result.status_code == 200
            status = result.json()["status"]
            if status not in ("queued", "running"):
                assert status == "succeeded"
                return path


async def test_analysis_workflow(submitted, submission_input):
    await run_analysis(submitted)
    response = await submitted.get(REPORTS)
    assert response.status_code == 200
    report, = response.json()
    assert report["submission_id"] == submission_input.submission_id
    assert report["analyzer_id"] == "length"
    assert report["findings"][0]["evidence"]


async def test_idempotency(submitted):
    path = await run_analysis(submitted)
    replay = await submitted.post(ANALYSIS, json=REQUEST)
    assert replay.status_code == 202
    assert path == "/jobs/" + replay.json()["job_id"]
    conflict = await submitted.post(ANALYSIS, json={**REQUEST, "analyzer_id": "template"})
    assert conflict.status_code == 409
    assert len((await submitted.get(REPORTS)).json()) == 1


async def test_student_access(submitted, headers, submission_input):
    path = await run_analysis(submitted)
    submitted.headers.pop("Authorization")
    assert (await submitted.get(REPORTS)).status_code == 401
    submitted.headers.update(headers["student-002"])
    forged = await submitted.post("/submissions", json=submission_input.model_dump())
    assert forged.status_code == 403
    assert (await submitted.get(REPORTS)).status_code == 404
    assert (await submitted.get(path)).status_code == 404
    assert (await submitted.post(path + "/cancel")).status_code == 404


async def test_teacher_access(submitted, headers):
    submitted.headers.update(headers["teacher-001"])
    path = await run_analysis(submitted)
    assert (await submitted.get(REPORTS)).status_code == 200
    submitted.headers.update(headers["teacher-002"])
    assert (await submitted.get(REPORTS)).status_code == 404
    assert (await submitted.get(path)).status_code == 404
    assert (await submitted.post(ANALYSIS, json=REQUEST)).status_code == 404
