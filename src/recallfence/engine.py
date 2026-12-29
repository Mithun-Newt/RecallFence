"""Deterministic evidence evaluation over validated RecallFence inputs."""

from collections.abc import Iterable
from dataclasses import dataclass
from heapq import heappop, heappush
from statistics import fmean

from .contracts import EvidenceSpan, RankedResult, RetrievalResults
from .intervals import Spans, difference, merge, source
from .jsonl import Inputs


@dataclass(frozen=True)
class QueryMetrics:
    covered: Spans
    covered_chars: int
    expected_chars: int
    completion_rank: int | None

    @property
    def recall(self) -> float:
        return self.covered_chars / self.expected_chars

    @property
    def mrr(self) -> float:
        return 0.0 if self.completion_rank is None else 1 / self.completion_rank

    @property
    def satisfied(self) -> bool:
        return self.covered_chars == self.expected_chars


@dataclass(frozen=True)
class Aggregate:
    recall: float
    mrr: float
    fully_satisfied: int


@dataclass(frozen=True)
class QueryComparison:
    query_id: str
    critical: bool
    baseline: QueryMetrics
    candidate: QueryMetrics
    lost: Spans
    recovered: Spans

    @property
    def recall_delta(self) -> float:
        return (self.candidate.covered_chars - self.baseline.covered_chars) / (
            self.baseline.expected_chars
        )

    @property
    def mrr_delta(self) -> float:
        return self.candidate.mrr - self.baseline.mrr


@dataclass(frozen=True)
class Comparison:
    k: int
    baseline: Aggregate
    candidate: Aggregate
    queries: tuple[QueryComparison, ...]

    @property
    def regressions(self) -> tuple[QueryComparison, ...]:
        return tuple(q for q in self.queries if q.lost or q.mrr_delta < 0)

    @property
    def recall_delta(self) -> float:
        return fmean(q.recall_delta for q in self.queries)

    @property
    def mrr_delta(self) -> float:
        return fmean(q.mrr_delta for q in self.queries)


def _check_k(k: int) -> None:
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")


def _coverage(expected: Spans, chunks: list[RankedResult]) -> QueryMetrics:
    # Scan in source order. At each position the lowest active rank is the
    # earliest prefix that covers it. Expired entries are removed lazily.
    ordered = iter(sorted(chunks, key=lambda r: (source(r), r.start)))
    chunk = next(ordered, None)
    active: list[tuple[int, int]] = []
    current_source: tuple[str, str] | None = None
    pieces: list[EvidenceSpan] = []
    latest = 0
    for span in expected:
        key = source(span)
        if key != current_source:
            active.clear()
            current_source = key
        pos = span.start
        while pos < span.end:
            while chunk is not None and (source(chunk), chunk.start) <= (key, pos):
                if source(chunk) == key:
                    heappush(active, (chunk.rank, chunk.end))
                chunk = next(ordered, None)
            while active and active[0][1] <= pos:
                heappop(active)
            stop = span.end
            if chunk is not None and source(chunk) == key:
                stop = min(stop, chunk.start)
            if active:
                rank, end = active[0]
                stop = min(stop, end)
                latest = max(latest, rank)
                pieces.append(
                    EvidenceSpan(document_id=key[0], revision=key[1], start=pos, end=stop)
                )
            pos = stop

    covered = merge(pieces)
    count = sum(s.end - s.start for s in covered)
    total = sum(s.end - s.start for s in expected)
    return QueryMetrics(covered, count, total, latest if count == total else None)


def evaluate(expected: Iterable[EvidenceSpan], run: RetrievalResults, k: int) -> QueryMetrics:
    """Evaluate one ranked list against the union of its expected spans."""
    _check_k(k)
    required = merge(expected)
    if not required:
        raise ValueError("expected evidence cannot be empty")
    return _coverage(required, run.results[:k])


def _aggregate(scores: Iterable[QueryMetrics]) -> Aggregate:
    rows = tuple(scores)
    return Aggregate(
        recall=fmean(row.recall for row in rows),
        mrr=fmean(row.mrr for row in rows),
        fully_satisfied=sum(row.satisfied for row in rows),
    )


def compare(inputs: Inputs, k: int) -> Comparison:
    """Compare two validated runs in stable query ID order."""
    _check_k(k)
    if not inputs.golden:
        raise ValueError("evaluation dataset cannot be empty")
    ids = inputs.golden.keys()
    if ids != inputs.baseline.keys() or ids != inputs.candidate.keys():
        raise ValueError("query IDs must match across all inputs")
    rows: list[QueryComparison] = []
    for key in sorted(ids):
        query = inputs.golden[key]
        baseline = inputs.baseline[key]
        candidate = inputs.candidate[key]
        if not key == query.query_id == baseline.query_id == candidate.query_id:
            raise ValueError(f"inconsistent query ID for {key!r}")
        before = evaluate(query.expected, baseline, k)
        after = evaluate(query.expected, candidate, k)
        rows.append(
            QueryComparison(
                key,
                query.critical,
                before,
                after,
                lost=difference(before.covered, after.covered),
                recovered=difference(after.covered, before.covered),
            )
        )
    return Comparison(
        k, _aggregate(q.baseline for q in rows), _aggregate(q.candidate for q in rows), tuple(rows)
    )
