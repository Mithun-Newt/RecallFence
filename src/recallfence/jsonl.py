"""Read golden queries and two compatible runs without accessing source documents."""

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .contracts import (
    BaselineRun,
    CandidateRun,
    DatasetMetadata,
    EvidenceSpan,
    GoldenHeader,
    GoldenQuery,
    RetrievalResults,
)


class InputError(ValueError):
    """Invalid input with a one-based file location."""


class CompatibilityError(InputError):
    """Incompatible dataset or source identity."""


@dataclass(frozen=True)
class Inputs:
    metadata: GoldenHeader
    golden: dict[str, GoldenQuery]
    baseline: dict[str, RetrievalResults]
    candidate: dict[str, RetrievalResults]


Model = TypeVar("Model", bound=BaseModel)
Row = TypeVar("Row", GoldenQuery, RetrievalResults)


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _parse(path: Path, line: int, raw: bytes, model: type[Model]) -> Model:
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
        return model.model_validate(data)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        field = ".".join(map(str, error["loc"])) or model.__name__
        raise InputError(f"{path}:{line}: {field}: {error['msg']}") from exc
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{path}:{line}: {exc}") from exc


def _check_sources(
    spans: Sequence[EvidenceSpan], header: DatasetMetadata, path: Path, line: int
) -> None:
    for span in spans:
        revision = header.source_revisions.get(span.document_id)
        if revision is None:
            raise CompatibilityError(f"{path}:{line}: undeclared document {span.document_id!r}")
        if revision != span.revision:
            raise CompatibilityError(
                f"{path}:{line}: {span.document_id!r} revision {span.revision!r}, "
                f"expected {revision!r}"
            )


def _rows(
    path: Path, lines: Iterator[bytes], header: DatasetMetadata, model: type[Row]
) -> dict[str, Row]:
    records: dict[str, Row] = {}
    seen: dict[str, int] = {}
    for line, raw in enumerate(lines, 2):
        row = _parse(path, line, raw, model)
        key = row.query_id
        if key in seen:
            raise InputError(
                f"{path}:{line}: duplicate query ID {key!r}, first on line {seen[key]}"
            )
        spans = row.expected if isinstance(row, GoldenQuery) else row.results
        _check_sources(spans, header, path, line)
        seen[key] = line
        records[key] = row
    return records


def _run(
    path: Path,
    model: type[BaselineRun] | type[CandidateRun],
    golden: GoldenHeader,
    queries: dict[str, GoldenQuery],
) -> dict[str, RetrievalResults]:
    with path.open("rb") as lines:
        header = _parse(path, 1, next(lines, b""), model)
        for field in ("dataset_id", "dataset_version", "source_revisions"):
            if getattr(header, field) != getattr(golden, field):
                raise CompatibilityError(f"{path}:1: {field} differs from golden metadata")
        records = _rows(path, lines, header, RetrievalResults)
    for line, key in enumerate(records, 2):
        if key not in queries:
            raise InputError(f"{path}:{line}: unexpected query ID {key!r}")
    for key in queries:
        if key not in records:
            raise InputError(f"{path}:{len(records) + 2}: missing query ID {key!r} at EOF")
    return records


def load_inputs(golden: Path, baseline: Path, candidate: Path) -> Inputs:
    """Load three UTF-8 files. Missing rows are reported at the next line at EOF."""
    with golden.open("rb") as lines:
        header = _parse(golden, 1, next(lines, b""), GoldenHeader)
        queries = _rows(golden, lines, header, GoldenQuery)
    if not queries:
        raise InputError(f"{golden}:2: expected at least one golden query")
    return Inputs(
        header,
        queries,
        _run(baseline, BaselineRun, header, queries),
        _run(candidate, CandidateRun, header, queries),
    )
