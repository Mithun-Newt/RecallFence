"""Half-open source interval operations. All outputs omit retrieval ranks."""

from collections.abc import Iterable

from .contracts import EvidenceSpan

Spans = tuple[EvidenceSpan, ...]


def source(span: EvidenceSpan) -> tuple[str, str]:
    return span.document_id, span.revision


def _piece(span: EvidenceSpan, start: int, end: int) -> EvidenceSpan:
    return EvidenceSpan(document_id=span.document_id, revision=span.revision, start=start, end=end)


def intersection(a: EvidenceSpan, b: EvidenceSpan) -> EvidenceSpan | None:
    start, end = max(a.start, b.start), min(a.end, b.end)
    if source(a) != source(b) or start >= end:
        return None
    return _piece(a, start, end)


def merge(spans: Iterable[EvidenceSpan]) -> Spans:
    """Coalesce touching and overlapping intervals within each source."""
    merged: list[EvidenceSpan] = []
    for span in sorted(spans, key=lambda s: (source(s), s.start, s.end)):
        if merged and source(merged[-1]) == source(span) and span.start <= merged[-1].end:
            last = merged[-1]
            merged[-1] = _piece(last, last.start, max(last.end, span.end))
        else:
            merged.append(_piece(span, span.start, span.end))
    return tuple(merged)


def difference(left: Iterable[EvidenceSpan], right: Iterable[EvidenceSpan]) -> Spans:
    """Return the portions of left absent from right, in source order."""
    cuts = iter(merge(right))
    cut = next(cuts, None)
    pieces: list[EvidenceSpan] = []
    for span in merge(left):
        cursor = span.start
        while cut is not None:
            if (source(cut), cut.end) <= (source(span), cursor):
                cut = next(cuts, None)
                continue
            overlap = intersection(span, cut)
            if overlap is None:
                break
            if cursor < overlap.start:
                pieces.append(_piece(span, cursor, overlap.start))
            cursor = overlap.end
            if cursor == span.end:
                break  # The same cut may also cover the next span.
            cut = next(cuts, None)
        if cursor < span.end:
            pieces.append(_piece(span, cursor, span.end))
    return tuple(pieces)
