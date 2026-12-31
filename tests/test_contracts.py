import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from recallfence.contracts import EvidenceSpan, GoldenQuery, RetrievalResults

SPAN = {"document_id": "文書", "revision": "r1", "start": 0, "end": 1}


@given(st.integers(), st.integers())
def test_interval(start: int, end: int) -> None:
    data = {**SPAN, "start": start, "end": end}
    if 0 <= start < end:
        assert EvidenceSpan.model_validate(data).model_dump() == data
    else:
        with pytest.raises(ValidationError):
            EvidenceSpan.model_validate(data)


@pytest.mark.parametrize("field", SPAN)
def test_required_span_fields(field: str) -> None:
    with pytest.raises(ValidationError):
        EvidenceSpan.model_validate({k: v for k, v in SPAN.items() if k != field})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("start", False),
        ("end", 1.0),
        ("end", "2"),
        ("document_id", " "),
        ("revision", 1),
        ("revision", ""),
        ("extra", None),
    ],
)
def test_strict_fields(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        EvidenceSpan.model_validate({**SPAN, field: value})


@pytest.mark.parametrize(
    "change", [{"query_id": ""}, {"query": "  "}, {"expected": []}, {"extra": 1}]
)
def test_invalid_golden(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GoldenQuery.model_validate({"query_id": "q", "query": "🌍", "expected": [SPAN], **change})


@pytest.mark.parametrize("ranks", [[0], [2], [1, 1], [1, 3], [2, 1], [True], ["1"]])
def test_invalid_ranks(ranks: list[object]) -> None:
    with pytest.raises(ValidationError):
        RetrievalResults.model_validate(
            {"query_id": "q", "results": [{**SPAN, "rank": rank} for rank in ranks]}
        )


def test_combining_accent_offsets() -> None:
    precomposed = "Caf\u00e9!"
    decomposed = "Cafe\u0301!"
    assert precomposed != decomposed
    assert len(precomposed) == 5
    assert len(decomposed) == 6
    assert precomposed[3:4] == "\u00e9"
    assert precomposed[4:5] == "!"
    assert decomposed[3:5] == "e\u0301"
    assert decomposed[5:6] == "!"

    # Normalizing after annotation invalidates the decomposed offsets:
    # the accent span now also takes the "!", and the "!" span is empty.
    normalized = unicodedata.normalize("NFC", decomposed)
    assert normalized == precomposed
    assert normalized[3:5] == "\u00e9!"
    assert normalized[5:6] == ""
