import json

from pydantic import ValidationError

from onlineschool.errors import SubmissionError
from onlineschool.ingestion.schemas import SubmissionInput


def _decode_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}

    for key, value in pairs:
        # json.loads допускает одиночные суррогаты, несовместимые с UTF-8.
        key.encode("utf-8")
        if isinstance(value, str):
            value.encode("utf-8")

        if key in result:
            raise SubmissionError(
                "invalid_json",
                key,
                "Повтор ключа в JSON не допускается",
            )

        result[key] = value

    return result


def _reject_constant(value: str) -> None:
    raise SubmissionError(
        "invalid_json",
        "json",
        f"Недопустимое значение: {value}",
    )


def validate_submission(payload: object) -> SubmissionInput:
    try:
        return SubmissionInput.model_validate(payload)
    except ValidationError as exc:
        error = exc.errors()[0]
        location = error["loc"]

        field = (
            ".".join(map(str, location))
            if location
            else "text/code" if isinstance(payload, dict) else "submission"
        )

        code = "schema_error"

        if (
            field == "schema_version"
            and isinstance(payload, dict)
            and type(payload.get("schema_version")) is int
            and payload["schema_version"] != 1
        ):
            code = "unsupported_version"

        raise SubmissionError(
            code=code,
            field=field,
            message=error["msg"],
        ) from exc


def decode_json(raw_json: str) -> object:
    try:
        return json.loads(
            raw_json,
            object_pairs_hook=_decode_object,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise SubmissionError(
            "invalid_json",
            "json",
            f"Ошибка JSON в строке {exc.lineno}, столбце {exc.colno}",
        ) from exc
    except UnicodeEncodeError as exc:
        raise SubmissionError("invalid_json", "json", "Некорректная строка Unicode") from exc
    except (ValueError, RecursionError) as exc:
        raise SubmissionError(
            "invalid_json", "json", "Слишком длинное число или слишком глубокая вложенность JSON",
        ) from exc


def parse_submission(raw_json: str) -> SubmissionInput:
    return validate_submission(decode_json(raw_json))
