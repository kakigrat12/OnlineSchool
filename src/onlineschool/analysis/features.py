import ast
import tokenize
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from io import StringIO

from onlineschool.domain import NGRAM_SIZE


TokenValue = tuple[int, str]
NGram = tuple[TokenValue, ...]
LineRange = tuple[int, int]


SKIP_TOKENS = frozenset({
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
    tokenize.ENCODING,
})


@dataclass(frozen=True, slots=True)
class CodeFeatures:
    occurrences: dict[NGram, LineRange]
    template_ranges: tuple[LineRange, ...]


class InvalidSourceError(ValueError):
    pass


def template_ranges(
    source: str,
    template: str,
    check_cancelled: Callable[[], None] | None = None,
) -> tuple[LineRange, ...]:
    if not template.strip():
        return ()

    source_lines = source.splitlines()
    template_lines = template.splitlines()
    width = len(template_lines)

    ranges = []
    for index in range(len(source_lines) - width + 1):
        if check_cancelled:
            check_cancelled()
        if source_lines[index:index + width] == template_lines:
            ranges.append((index + 1, index + width))
    return tuple(ranges)


def extract_features(
    source: str,
    template: str,
    check_cancelled: Callable[[], None] | None = None,
) -> CodeFeatures:
    ranges = template_ranges(source, template, check_cancelled)

    excluded_lines = {
        line
        for start, end in ranges
        for line in range(start, end + 1)
    }

    occurrences: dict[NGram, LineRange] = {}
    window: deque[tokenize.TokenInfo] = deque(maxlen=NGRAM_SIZE)

    try:
        ast.parse(source)

        tokens = tokenize.generate_tokens(
            StringIO(source, newline=None).readline
        )

        for token in tokens:
            if check_cancelled:
                check_cancelled()
            if token.type in SKIP_TOKENS:
                continue

            if token.type == tokenize.ERRORTOKEN:
                raise InvalidSourceError(
                    "Недопустимый токен"
                )

            window.append(token)

            if len(window) < NGRAM_SIZE:
                continue

            start = window[0].start[0]
            end = window[-1].end[0]

            if any(
                line in excluded_lines
                for line in range(start, end + 1)
            ):
                continue

            gram = tuple(
                (item.type, item.string)
                for item in window
            )

            occurrences.setdefault(gram, (start, end))

    except (SyntaxError, tokenize.TokenError) as exc:
        raise InvalidSourceError(
            f"Некорректный Python: {exc}"
        ) from exc

    return CodeFeatures(
        occurrences=occurrences,
        template_ranges=ranges,
    )
