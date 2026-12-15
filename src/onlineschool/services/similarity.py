
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache

from onlineschool.domain import (
    AnalysisContext,
    SimilarityResult,
    Submission,
)
from onlineschool.analysis.features import (
    CodeFeatures,
    InvalidSourceError,
    extract_features,
)
from onlineschool.analysis.index import InvertedIndex
from onlineschool.analysis.comparison import compare_features
from onlineschool.hashing import stable_hash, submission_hash
from onlineschool.repository import SubmissionRepository


@dataclass(frozen=True, slots=True)
class SimilaritySearchResult:
    matches: tuple[SimilarityResult, ...]
    undefined: tuple[SimilarityResult, ...]
    errors: tuple[SimilarityResult, ...]
    comparison_count: int


@dataclass(frozen=True, slots=True)
class _IndexSnapshot:
    submissions: tuple[Submission, ...]
    index: InvertedIndex
    invalid_ids: frozenset[str]


class SimilarityService:
    def __init__(
        self,
        repository: SubmissionRepository,
    ) -> None:
        self._repository = repository
        self._cached_submission_hash = cache(submission_hash)
        self._feature_cache: dict[
            tuple[str, str], CodeFeatures | str
        ] = {}
        self._index_cache: dict[str, _IndexSnapshot] = {}

    def _get_features(
        self,
        submission: Submission,
        context: AnalysisContext,
        config_hash: str,
    ) -> CodeFeatures:
        key = (self._cached_submission_hash(submission), config_hash)

        if key not in self._feature_cache:
            try:
                self._feature_cache[key] = extract_features(
                    submission.code,
                    context.assignment.allowed_template,
                )
            except InvalidSourceError as exc:
                self._feature_cache[key] = str(exc)
                raise

        features = self._feature_cache[key]

        if isinstance(features, str):
            raise InvalidSourceError(features)

        return features

    def _get_index(
        self,
        submissions: tuple[Submission, ...],
        context: AnalysisContext,
        config_hash: str,
    ) -> _IndexSnapshot:
        cached = self._index_cache.get(config_hash)

        if cached is not None and cached.submissions == submissions:
            return cached

        entries: list[tuple[str, CodeFeatures]] = []
        invalid_ids: set[str] = set()

        for submission in submissions:
            try:
                features = self._get_features(
                    submission, context, config_hash,
                )
            except InvalidSourceError:
                invalid_ids.add(submission.submission_id)
                continue

            entries.append((submission.submission_id, features))

        snapshot = _IndexSnapshot(
            submissions=submissions,
            index=InvertedIndex(config_hash, entries),
            invalid_ids=frozenset(invalid_ids),
        )

        self._index_cache[config_hash] = snapshot

        return snapshot

    def compare(
        self,
        submission: Submission,
        context: AnalysisContext,
        k: int = 5,
        *,
        use_index: bool = False,
    ) -> SimilaritySearchResult:
        if type(k) is not int or k < 1:
            raise ValueError("k должен быть положительным целым")

        if submission.assignment_id != context.assignment.assignment_id:
            raise ValueError("Контекст относится к другому заданию")

        config_hash = stable_hash(context.feature_config_payload())

        first = self._get_features(
            submission,
            context,
            config_hash,
        )

        matches: list[SimilarityResult] = []
        undefined: list[SimilarityResult] = []
        errors: list[SimilarityResult] = []
        comparison_count = 0

        candidates: Iterable[Submission] = (
            self._repository.get_by_assignment(
                submission.assignment_id
            )
        )

        selected_ids: set[str] | None = None

        if use_index:
            submissions = tuple(candidates)
            candidates = submissions

            snapshot = self._get_index(
                submissions, context, config_hash,
            )

            selected_ids = snapshot.index.candidate_ids(first)
            selected_ids.update(snapshot.invalid_ids)

        for candidate in candidates:
            if (
                candidate.submission_id == submission.submission_id
                or candidate.student_id == submission.student_id
            ):
                continue

            if (
                selected_ids is not None
                and candidate.submission_id not in selected_ids
            ):
                continue

            try:
                second = self._get_features(
                    candidate,
                    context,
                    config_hash,
                )
            except InvalidSourceError as exc:
                errors.append(
                    SimilarityResult(
                        submission_id=submission.submission_id,
                        candidate_id=candidate.submission_id,
                        score=None,
                        evidence=(),
                        explanation=str(exc),
                    )
                )
                continue

            result = compare_features(
                submission.submission_id,
                candidate.submission_id,
                first,
                second,
            )

            comparison_count += 1

            if result.score is None:
                undefined.append(result)
            elif result.score > 0:
                matches.append(result)

        matches.sort(
            key=lambda result: (
                -(result.score or 0.0),
                result.candidate_id,
            )
        )

        return SimilaritySearchResult(
            matches=tuple(matches[:k]),
            undefined=tuple(undefined),
            errors=tuple(errors),
            comparison_count=comparison_count,
        )
