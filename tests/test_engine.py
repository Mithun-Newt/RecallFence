from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from recallfence.contracts import (
    EvidenceSpan,
    GoldenHeader,
    GoldenQuery,
    RankedResult,
    RetrievalResults,
)
from recallfence.engine import Aggregate, compare, evaluate
from recallfence.intervals import difference, intersection, merge
from recallfence.jsonl import Inputs, load_inputs


def span(start: int, end: int, doc: str = "a", rev: str = "1") -> EvidenceSpan:
    return EvidenceSpan(document_id=doc, revision=rev, start=start, end=end)


def run(*chunks: EvidenceSpan) -> RetrievalResults:
    return RetrievalResults(
        query_id="q",
        results=[RankedResult(rank=i, **s.model_dump()) for i, s in enumerate(chunks, 1)],
    )


def dataset(
    expected: list[EvidenceSpan], before: RetrievalResults, after: RetrievalResults
) -> Inputs:
    header = GoldenHeader(
        kind="golden",
        schema_version="1",
        dataset_id="test",
        dataset_version="v1",
        source_revisions={"a": "1", "b": "1"},
    )
    query = GoldenQuery(query_id="q", query="?", expected=expected, critical=True)
    return Inputs(header, {"q": query}, {"q": before}, {"q": after})


def test_operations() -> None:
    a = span(1, 5)
    assert intersection(a, span(3, 8)) == span(3, 5)
    for other in [span(5, 7), span(1, 5, "b"), span(1, 5, rev="2")]:
        assert intersection(a, other) is None
        assert difference([a], [other]) == (a,)
        assert evaluate([a], run(other), 1).recall == 0
    assert merge([span(5, 7), a, a, span(2, 3), span(1, 5, "b")]) == (span(1, 7), span(1, 5, "b"))
    assert difference([span(0, 5), span(6, 10)], [span(1, 2), span(4, 8)]) == (
        span(0, 1),
        span(2, 4),
        span(8, 10),
    )
    with pytest.raises(ValidationError):
        span(2, 2)


def test_hand_calculated_multi_document() -> None:
    expected = [span(0, 5), span(3, 8), span(0, 2, "b")]
    before = run(span(0, 6), span(0, 6), span(0, 1, "b"))
    after = run(span(0, 2, "b"), span(4, 10), span(0, 5))
    data = dataset(expected, before, after)
    q = compare(data, 2).queries[0]
    assert q.critical
    assert q.baseline.expected_chars == 10
    assert q.baseline.recall == q.candidate.recall == 0.6
    assert q.lost == (span(0, 4),)
    assert q.recovered == (span(6, 8), span(0, 2, "b"))
    assert compare(data, 2).regressions == (q,)
    full = compare(data, 99)
    assert full.baseline == Aggregate(0.7, 0, 0)
    assert full.candidate == Aggregate(1, 1 / 3, 1)
    assert full.recall_delta == 0.3
    assert full.mrr_delta == 1 / 3
    assert full.regressions == ()


def test_macro_average_and_integer_satisfaction() -> None:
    size = 10**20
    data = dataset([span(0, size)], run(), run(span(0, size - 1)))
    data.golden["z"] = GoldenQuery(query_id="z", query="?", expected=[span(0, 1)])
    data.baseline["z"] = data.candidate["z"] = RetrievalResults(query_id="z", results=[])
    result = compare(data, 1)
    assert result.candidate == Aggregate(0.5, 0, 0)
    assert not result.queries[0].candidate.satisfied
    assert result.queries[0].candidate.covered_chars == size - 1
    assert not result.queries[1].critical


def test_fixtures() -> None:
    root = Path(__file__).parent / "fixtures"
    data = load_inputs(root / "golden.jsonl", root / "baseline.jsonl", root / "candidate.jsonl")
    one = compare(data, 1)
    assert one.candidate == Aggregate(8 / 15, 0.4, 2)
    assert one.queries[3].lost == (span(3, 4, "guide", "r1"),)
    two = compare(data, 2)
    assert two.baseline == Aggregate(1, 1, 5)
    assert two.candidate == Aggregate(0.6, 0.5, 3)
    assert [q.query_id for q in two.regressions] == ["empty", "missing", "overlap"]
    assert two.queries[3].recall_delta == 0
    assert two.queries[3].mrr_delta == -0.5
    assert two.queries[3].lost == ()


@pytest.mark.parametrize("k", [True, False, -1, 0, 1.2, "1", None])
def test_invalid_k(k: int) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        compare(dataset([span(1, 2)], run(), run()), k)
    with pytest.raises(ValueError, match="positive integer"):
        evaluate([span(1, 2)], run(), k)


def test_invalid_inputs() -> None:
    data = dataset([span(1, 2)], run(), run())
    with pytest.raises(ValueError, match="empty"):
        compare(Inputs(data.metadata, {}, {}, {}), 1)
    with pytest.raises(ValueError, match="empty"):
        evaluate([], run(), 1)
    with pytest.raises(ValueError, match="IDs"):
        compare(replace(data, candidate={}), 1)
    with pytest.raises(ValidationError):
        GoldenQuery.model_validate(dict(query_id="q", query="?", expected=[span(1, 2)], critical=1))


@st.composite
def spans(draw: st.DrawFn) -> EvidenceSpan:
    start = draw(st.integers(0, 15))
    return span(start, draw(st.integers(start + 1, 20)), draw(st.sampled_from(["a", "b"])))


def points(items: tuple[EvidenceSpan, ...] | list[EvidenceSpan]) -> set[tuple[str, str, int]]:
    return {(s.document_id, s.revision, i) for s in items for i in range(s.start, s.end)}


@given(
    st.lists(spans(), min_size=1, max_size=7),
    st.lists(spans(), max_size=10),
    st.lists(spans(), max_size=8),
)
def test_against_character_sets(
    expected: list[EvidenceSpan], chunks: list[EvidenceSpan], other: list[EvidenceSpan]
) -> None:
    required = points(expected)
    seen: set[tuple[str, str, int]] = set()
    rank = None
    previous = 0.0
    ranked = run(*chunks)
    for k in range(1, len(chunks) + 2):
        seen.update(points(chunks[k - 1 : k]))
        if rank is None and required <= seen:
            rank = k
        actual = evaluate(expected, ranked, k)
        assert previous <= actual.recall <= 1
        assert actual.recall == len(required & seen) / len(required)
        assert actual.completion_rank == rank
        assert points(actual.covered) == required & seen
        previous = actual.recall
    doubled = run(*chunks, *chunks)
    assert evaluate(expected, doubled, 2 * len(chunks) + 1).recall == previous
    data = dataset(expected, ranked, run(*other))
    row = compare(data, 20).queries[0]
    assert points(row.lost) == (required & seen) - points(other)
    assert points(row.recovered) == (required & points(other)) - seen
    same = compare(replace(data, candidate=data.baseline), 20)
    assert same.recall_delta == same.mrr_delta == 0
    assert same.regressions == ()
    assert same.queries[0].lost == same.queries[0].recovered == ()


@given(st.lists(spans(), min_size=1, max_size=6), st.integers(1, 19))
def test_changed_boundaries(expected: list[EvidenceSpan], cut: int) -> None:
    whole = evaluate(expected, run(span(0, 20)), 2)
    split = evaluate(expected, run(span(cut, 20), span(0, cut)), 2)
    assert whole.covered == split.covered
    assert whole.recall == split.recall
