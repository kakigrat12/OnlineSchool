import pytest

from onlineschool.ingestion.schemas import SubmissionInput, AiDeclaration


@pytest.fixture
def submission_input() -> SubmissionInput:
    return SubmissionInput(
        schema_version=1,
        submission_id="sub-001",
        student_id="student-001",
        assignment_id="assignment-01",
        submitted_at="2026-10-25T18:30:00+03:00",
        text="Это тестовая работа студента.\nВторая строка текста.",
        code="print('Hello, World!')",
        template_id=None,
        ai_declaration=AiDeclaration(
            used=True,
            tool="ChatGPT",
            purpose="Объяснение синтаксиса Python",
            verified_by_student=True,
        ),
    )
