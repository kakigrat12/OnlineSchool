from datetime import datetime

from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    field_validator,
    model_validator,
)


class AiDeclaration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    used: bool
    tool: str | None
    purpose: str | None
    verified_by_student: bool

    @field_validator("tool", "purpose")
    @classmethod
    def validate_optional_string(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Допускается непустая строка либо null")
        return value

    @model_validator(mode="after")
    def validate_ai_usage(self) -> Self:
        if self.used and (self.tool is None or self.purpose is None):
            raise ValueError(
                "При used=True необходимо указать tool и purpose"
            )
        return self


class SubmissionInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    schema_version: int
    submission_id: str
    student_id: str
    assignment_id: str
    submitted_at: str
    text: str
    code: str
    template_id: str | None
    ai_declaration: AiDeclaration

    @field_validator("schema_version")
    @classmethod
    def validate_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("Поддерживается только версия схемы 1")
        return value

    @field_validator(
        "submission_id",
        "student_id",
        "assignment_id",
        "template_id",
    )
    @classmethod
    def validate_identifier(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Идентификатор не должен быть пустым")
        return value

    @field_validator("submitted_at")
    @classmethod
    def validate_timestamp(cls, value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(
                "Некорректная дата ISO 8601"
            ) from exc

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                "Дата должна содержать часовой пояс"
            )

        return value

    @model_validator(mode="after")
    def validate_content(self) -> Self:
        if not self.text.strip() and not self.code.strip():
            raise ValueError(
                "Хотя бы одно поле text или code должно быть непустым"
            )
        return self
