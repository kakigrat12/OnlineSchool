from onlineschool.domain import Submission, AiDeclaration
from onlineschool.ingestion.schemas import SubmissionInput


def to_domain(source: SubmissionInput) -> Submission:
    return Submission(
        schema_version=source.schema_version,
        submission_id=source.submission_id,
        student_id=source.student_id,
        assignment_id=source.assignment_id,
        submitted_at=source.submitted_at,
        text=source.text,
        code=source.code,
        template_id=source.template_id,
        ai_declaration=AiDeclaration(
            used=source.ai_declaration.used,
            tool=source.ai_declaration.tool,
            purpose=source.ai_declaration.purpose,
            verified_by_student=source.ai_declaration.verified_by_student,
        ),
    )
