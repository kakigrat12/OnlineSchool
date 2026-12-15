from collections.abc import Iterable

from onlineschool.analysis.features import CodeFeatures, NGram


class InvertedIndex:
    version = "1.0"

    def __init__(
        self,
        config_hash: str,
        entries: Iterable[tuple[str, CodeFeatures]],
    ) -> None:
        self.config_hash = config_hash
        self._postings: dict[NGram, set[str]] = {}
        self._empty_ids: set[str] = set()

        for submission_id, features in entries:
            if not features.occurrences:
                self._empty_ids.add(submission_id)
                continue

            for gram in features.occurrences:
                self._postings.setdefault(
                    gram, set()
                ).add(submission_id)

    def candidate_ids(self, features: CodeFeatures) -> set[str]:
        if not features.occurrences:
            return self._empty_ids.copy()

        candidates: set[str] = set()

        for gram in features.occurrences:
            candidates.update(self._postings.get(gram, ()))

        return candidates