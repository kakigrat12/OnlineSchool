from abc import ABC, abstractmethod
from datetime import datetime, timezone
from uuid import uuid4

from onlineschool.domain import (
    Submission,
    AnalysisContext,
    AnalysisReport,
    Evidence,
    Finding,
)
from onlineschool.hashing import stable_hash, submission_hash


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


#region Реализации анализаторов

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

    @staticmethod
    def _template_ranges(
        source_code: str,
        template: str,
    ) -> tuple[tuple[int, int], ...]:
        if not template.strip():
            return ()

        source_lines = source_code.splitlines()
        template_lines = template.splitlines()
        width = len(template_lines)

        return tuple(
            (index + 1, index + width)
            for index in range(len(source_lines) - width + 1)
            if source_lines[index:index + width] == template_lines
        )

    def analyze(
            self,
            submission: Submission,
            context: AnalysisContext,
    ) -> AnalysisReport:
        ranges = self._template_ranges(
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

#endregion