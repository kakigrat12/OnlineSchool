from abc import ABC, abstractmethod
from datetime import datetime, timezone
from uuid import uuid4

from onlineschool.domain import (
    AnalysisContext,
    AnalysisReport,
    Evidence,
    Finding,
    Submission,
)
from onlineschool.analysis.comparison import requires_review
from onlineschool.analysis.features import InvalidSourceError, template_ranges
from onlineschool.hashing import stable_hash, submission_hash
from onlineschool.services.similarity import SimilarityService


class Analyzer(ABC):

    @property
    @abstractmethod
    def analyzer_id(self) -> str:
        ...

    @property
    @abstractmethod
    def analyzer_version(self) -> str:
        ...

    @abstractmethod
    def analyze(
        self,
        submission: Submission,
        context: AnalysisContext,
    ) -> AnalysisReport:
        ...

    def _make_report(
            self,
            submission: Submission,
            context: AnalysisContext,
            findings: tuple[Finding, ...],
            *,
            review_required: bool = False,
    ) -> AnalysisReport:
        return AnalysisReport(
            report_id=str(uuid4()),
            submission_id=submission.submission_id,
            submission_hash=submission_hash(submission),
            analyzer_id=self.analyzer_id,
            analyzer_version=self.analyzer_version,
            config_hash=stable_hash(context.config_payload()),
            findings=findings,
            created_at=datetime.now(timezone.utc).isoformat(),
            review_required=review_required,
        )


# region Реализации анализаторов

class LengthAnalyzer(Analyzer):
    analyzer_id = "length"
    analyzer_version = "1.0"

    @staticmethod
    def _nonempty_line_numbers(text: str) -> tuple[int, ...]:
        return tuple(
            number
            for number, line in enumerate(text.splitlines(), start=1)
            if line.strip()
        )

    def analyze(
        self,
        submission: Submission,
        context: AnalysisContext,
    ) -> AnalysisReport:
        text_lines = self._nonempty_line_numbers(submission.text)
        code_lines = self._nonempty_line_numbers(submission.code)

        evidence = tuple(
            Evidence(
                submission_id=submission.submission_id,
                field=field,
                start_line=number,
                end_line=number,
            )
            for field, numbers in (
                ("text", text_lines),
                ("code", code_lines),
            )
            for number in numbers
        )

        finding = Finding(
            kind="rubric_feedback",
            score=None,
            evidence=evidence,
            explanation=(
                f"Непустые строки: текст — {len(text_lines)}, "
                f"код — {len(code_lines)}. "
                "Длина не оценивает корректность решения."
            ),
        )

        return self._make_report(
            submission,
            context,
            (finding,),
        )


class TemplateAnalyzer(Analyzer):
    analyzer_id = "template"
    analyzer_version = "1.0"

    def analyze(
            self,
            submission: Submission,
            context: AnalysisContext,
    ) -> AnalysisReport:
        ranges = template_ranges(
            submission.code,
            context.assignment.allowed_template,
        )

        evidence = tuple(
            Evidence(
                submission_id=submission.submission_id,
                field="code",
                start_line=start,
                end_line=end,
            )
            for start, end in ranges
        )

        explanation = (
            f"Найдены разрешённые блоки шаблона: {len(ranges)}. "
            "Это допустимое совпадение, а не основание санкции."
            if ranges
            else "Точное совпадение с разрешённым шаблоном "
                 "не найдено. Нечёткое сходство не проверялось."
        )

        finding = Finding(
            kind="similarity",
            score=None,
            evidence=evidence,
            explanation=explanation,
        )

        return self._make_report(
            submission,
            context,
            (finding,),
        )


class SimilarityAnalyzer(Analyzer):
    analyzer_id = "similarity"
    analyzer_version = "1.1"

    def __init__(self, service: SimilarityService) -> None:
        self._service = service

    def analyze(
        self,
        submission: Submission,
        context: AnalysisContext,
    ) -> AnalysisReport:
        try:
            result = self._service.compare(
                submission,
                context,
                use_index=True,
            )
        except InvalidSourceError as exc:
            finding = Finding(
                kind="processing_error",
                score=None,
                evidence=(),
                explanation=str(exc),
            )

            return self._make_report(
                submission,
                context,
                (finding,),
            )

        findings = [
            Finding(
                kind="similarity",
                score=match.score,
                evidence=match.evidence,
                explanation=match.explanation,
                candidate_id=match.candidate_id,
            )
            for match in (*result.matches, *result.undefined)
        ]

        findings.extend(
            Finding(
                kind="processing_error",
                score=None,
                evidence=(),
                explanation=error.explanation,
                candidate_id=error.candidate_id,
            )
            for error in result.errors
        )

        if not findings:
            findings.append(
                Finding(
                    kind="similarity",
                    score=None,
                    evidence=(),
                    explanation=(
                        "Положительные совпадения не найдены. "
                        f"Выполнено сравнений: "
                        f"{result.comparison_count}."
                    ),
                )
            )

        review_required = any(
            requires_review(
                match.score,
                context.review_threshold,
            )
            for match in result.matches
        )

        return self._make_report(
            submission,
            context,
            tuple(findings),
            review_required=review_required,
        )

# endregion