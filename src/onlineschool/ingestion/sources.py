from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path

from onlineschool.errors import SubmissionError
from onlineschool.ingestion.parser import decode_json


@dataclass(frozen=True, slots=True)
class SourceRecord:
    line_no: int
    raw: object = None
    error: SubmissionError | None = None


class SubmissionSource(ABC):

    @abstractmethod
    def open(self) -> AbstractContextManager[Iterator[SourceRecord]]:
        ...


# region Реализации источников

class JSONLSource(SubmissionSource):

    def __init__(self, path: Path) -> None:
        self._path = path

    @staticmethod
    def _read_records(lines: Iterator[str]) -> Iterator[SourceRecord]:
        for line_no, line in enumerate(lines, start=1):
            try:
                raw = decode_json(line)
            except SubmissionError as exc:
                yield SourceRecord(line_no=line_no, error=exc)
                continue

            yield SourceRecord(line_no=line_no, raw=raw)

    @contextmanager
    def open(self) -> Iterator[Iterator[SourceRecord]]:
        with self._path.open(encoding="utf-8") as file:
            yield self._read_records(file)


class InMemorySource(SubmissionSource):

    def __init__(self, records: Iterable[object]) -> None:
        self._records = tuple(records)

    @contextmanager
    def open(self) -> Iterator[Iterator[SourceRecord]]:
        yield (
            SourceRecord(line_no=line_no, raw=raw)
            for line_no, raw in enumerate(self._records, start=1)
        )

# endregion