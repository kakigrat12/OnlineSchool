from dataclasses import replace

from pydantic import BaseModel, ConfigDict, Field

from onlineschool.domain import AnalysisReport


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    analyzer_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)


def student_report(report: AnalysisReport) -> AnalysisReport:
    findings = []
    for finding in report.findings:
        if finding.candidate_id is not None:
            if finding.kind == "processing_error":
                continue
            explanation = (
                "Недостаточно данных для сравнения."
                if finding.score is None
                else f"Сходство по токеновым 3-граммам: {finding.score:.3f}. "
                     "Сходство не доказывает списывание."
            )
            finding = replace(
                finding,
                candidate_id=None,
                explanation=explanation,
                evidence=tuple(
                    item for item in finding.evidence
                    if item.submission_id == report.submission_id
                ),
            )
        findings.append(finding)
    return replace(report, findings=tuple(findings))
