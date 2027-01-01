"""Offline adapter for synthetic RAGOps query traces. Requires only Python 3.11+."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path
from typing import Any, NoReturn

Record = dict[str, Any]


def unique(pairs: list[tuple[str, Any]]) -> Record:
    result: Record = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def invalid_number(token: str) -> NoReturn:
    raise ValueError(f"invalid JSON number {token}")


def parse(raw: bytes) -> Record:
    try:
        value = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_number
        )
    except RecursionError as exc:
        raise ValueError("JSON nesting too deep") from exc
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def manifest(path: Path) -> Record:
    try:
        return parse(path.read_bytes())
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"expected nonblank {field}")
    value.encode("utf-8")
    return value


def strings(value: object, field: str) -> dict[str, str]:
    if not isinstance(value, dict) or not value:
        raise ValueError(f"expected nonempty {field} mapping")
    return {text(k, field): text(v, field) for k, v in value.items()}


def rows(path: Path, field: str) -> dict[str, Record]:
    records: dict[str, Record] = {}
    with path.open("rb") as stream:
        for number, raw in enumerate(stream, 1):
            try:
                row = parse(raw)
                key = text(row.get(field), field)
                if key in records:
                    raise ValueError(f"duplicate {field} {key!r}")
                records[key] = row
            except ValueError as exc:
                raise ValueError(f"{path.name}:{number}: {exc}") from exc
    return records


class Ambiguous(ValueError):
    """More than one source location could supply the requested evidence."""


def inline_view(source: str) -> tuple[str, list[int], list[tuple[int, int]]]:
    """Drop only paired, unescaped, single backticks around unpadded inline text."""
    if "\\`" in source or "``" in source or "~~~" in source:
        raise ValueError("unsupported escaped, repeated or fenced delimiters")
    positions = []
    pairs = []
    opening = None
    for index, char in enumerate(source):
        if char != "`":
            positions.append(index)
        elif opening is None:
            opening = index
        else:
            body = source[opening + 1 : index]
            if len(body.splitlines()) != 1 or body.strip() != body:
                raise ValueError("unsupported multiline or padded inline code")
            pairs.append((opening, index))
            opening = None
    if opening is not None:
        raise ValueError("unmatched backtick")
    return "".join(source[i] for i in positions), positions, pairs


def locate(
    passage: str, view: str, positions: list[int] | None, source: str
) -> list[tuple[int, int]]:
    if positions is not None and "`" in passage:
        raise ValueError("literal backtick in reference requires strict mode")
    start = view.find(passage)
    if start < 0:
        raise ValueError("unmatched evidence")
    if view.find(passage, start + 1) >= 0:
        raise Ambiguous("ambiguous evidence")
    end = start + len(passage)
    if positions is None:
        return [(start, end)]
    matched = positions[start:end]
    spans = []
    left = matched[0]
    for prev, cur in pairwise(matched):
        if cur != prev + 1:
            spans.append((left, prev + 1))
            left = cur
    spans.append((left, matched[-1] + 1))
    if "".join(source[a:b] for a, b in spans) != passage:
        raise ValueError("source reconstruction failed")
    return spans


def golden(
    case: Record,
    docs: dict[str, str],
    revisions: dict[str, str],
    *,
    inline: bool = False,
    details: Record | None = None,
) -> Record:
    doc = text(case.get("source_document_id"), "source_document_id")
    if doc not in docs:
        raise ValueError("unknown reference document")
    refs = case.get("reference_contexts")
    if case.get("is_answerable", True) is not True or not isinstance(refs, list) or not refs:
        raise ValueError("unsupported case: answerable evidence required")
    source = docs[doc]
    view = source
    positions = None
    if inline:
        view, positions, pairs = inline_view(source)
        if details is not None:
            details["delimiter_pairs"] = pairs
    expected: list[Record] = []
    for index, ref in enumerate(refs):
        passage = text(ref, "reference passage")
        spans = locate(passage, view, positions, source)
        if details is not None:
            details.setdefault("references", []).append(
                dict(
                    index=index,
                    intervals=spans,
                    method="inline-code" if len(spans) > 1 else "exact",
                )
            )
        expected.extend(
            dict(document_id=doc, revision=revisions[doc], start=a, end=b) for a, b in spans
        )
    critical = case.get("critical", False)
    if type(critical) is not bool:
        raise ValueError("invalid critical flag")
    return dict(
        query_id=case["id"],
        query=text(case.get("question"), "question"),
        expected=expected,
        critical=critical,
    )


def verified_span(
    chunk: object,
    docs: dict[str, str],
    revisions: dict[str, str],
    rank: int,
    corrections: list[Record],
) -> Record:
    if not isinstance(chunk, dict) or not isinstance(chunk.get("metadata"), dict):
        raise ValueError("missing chunk metadata")
    meta = chunk["metadata"]
    doc = text(chunk.get("document_id"), "document_id")
    body = text(chunk.get("text"), "chunk text")
    if doc not in docs:
        raise ValueError("unknown chunk document")
    for field in ("document_id", "text", "chunk_id"):
        if field in meta and meta[field] != chunk.get(field):
            raise ValueError(f"conflicting metadata {field}")
    for record in (chunk, meta):
        if record.get("revision", revisions[doc]) != revisions[doc]:
            raise ValueError("incompatible chunk revision")
    a, b = meta.get("start_char"), meta.get("end_char")
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(docs[doc]):
        raise ValueError("invalid character offsets")
    window = docs[doc][a:b]
    if window != body:
        if window.strip() != body:
            raise ValueError("source slice mismatch")
        start = a + len(window) - len(window.lstrip())
        end = a + len(window.rstrip())
        if docs[doc][start:end] != body:
            raise ValueError("unverified whitespace correction")
        corrections.append(
            dict(rank=rank, document_id=doc, original=[a, b], corrected=[start, end])
        )
        a, b = start, end
    return dict(rank=rank, document_id=doc, revision=revisions[doc], start=a, end=b)


def run(
    path: Path,
    cases: dict[str, Record],
    docs: dict[str, str],
    revisions: dict[str, str],
    audit: Record,
) -> list[Record]:
    sidecar = manifest(path.with_suffix(".json"))
    if sidecar.get("source_revisions") != revisions:
        raise ValueError(f"{path.name}: incompatible source revisions")
    mapping = strings(sidecar.get("trace_to_query"), "trace_to_query")
    if set(mapping.values()) != cases.keys() or len(mapping) != len(cases):
        raise ValueError(f"{path.name}: require one trace per golden query")
    traces = rows(path, "trace_id")
    if traces.keys() != mapping.keys():
        raise ValueError(f"{path.name}: missing or unmapped traces")
    output = []
    for key, query_id in sorted(mapping.items(), key=lambda pair: pair[1]):
        trace = traces[key]
        if trace.get("endpoint") != "/query" or trace.get("query") != cases[query_id]["question"]:
            raise ValueError(f"{path.name}: invalid endpoint or query for {key!r}")
        chunks = trace.get("retrieved_chunks")
        if not isinstance(chunks, list):
            raise ValueError(f"{path.name}: missing retrieved_chunks for {key!r}")
        corrections: list[Record] = []
        audit[query_id] = dict(trace_id=key, count=len(chunks), corrections=corrections)
        results = []
        for rank, chunk in enumerate(chunks, 1):
            try:
                results.append(verified_span(chunk, docs, revisions, rank, corrections))
            except ValueError as exc:
                raise ValueError(f"{path.name}: {key!r} rank {rank}: {exc}") from exc
        output.append(dict(query_id=query_id, results=results))
    return output


def audit_cases(
    path: Path, docs: dict[str, str], revisions: dict[str, str], inline: bool, audit: Record
) -> None:
    """Inspect each line, including duplicate IDs, without selecting a scoring subset."""
    entries: list[Record] = []
    counts: Counter[str] = Counter()
    with path.open("rb") as stream:
        for line, raw in enumerate(stream, 1):
            entry: Record = dict(line=line, method=audit["method"], status="unsupported")
            entries.append(entry)
            try:
                case = parse(raw)
                key = text(case.get("id"), "id")
                entry["query_id"] = key
                counts[key] += 1
                entry["document_id"] = text(case.get("source_document_id"), "source_document_id")
                golden(case, docs, revisions, inline=inline, details=entry)
            except Ambiguous as exc:
                entry.update(status="ambiguous", reason=str(exc))
            except ValueError as exc:
                entry["reason"] = str(exc)
            else:
                entry["status"] = "supported"
    if not entries:
        raise ValueError("empty benchmark")
    totals = dict(supported=0, unsupported=0, ambiguous=0)
    for entry in entries:
        if counts[entry.get("query_id", "")] > 1:
            entry.update(status="unsupported", reason="duplicate case ID")
        totals[entry["status"]] += 1
    audit.update(cases=entries, counts=totals)


def convert(args: argparse.Namespace, audit: Record) -> dict[str, str]:
    snapshot = manifest(args.snapshot)
    docs = strings(snapshot.get("documents"), "documents")
    revisions = {
        k: "sha256:" + hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in docs.items()
    }
    header = dict(
        schema_version="1",
        dataset_id=text(snapshot.get("dataset_id"), "dataset_id"),
        dataset_version=text(snapshot.get("dataset_version"), "dataset_version"),
        source_revisions=revisions,
    )
    audit.update(header)
    audit["method"] = "inline-code" if args.inline_code else "strict"
    if args.audit_only:
        audit_cases(args.cases, docs, revisions, args.inline_code, audit)
        return {}
    cases = rows(args.cases, "id")
    if not cases:
        raise ValueError("empty benchmark")
    records: dict[str, list[Record]] = {"golden": []}
    for key in sorted(cases):
        details: Record | None = None
        if args.inline_code:
            details = {}
            audit.setdefault("mappings", {})[key] = details
        try:
            records["golden"].append(
                golden(cases[key], docs, revisions, inline=args.inline_code, details=details)
            )
        except ValueError as exc:
            raise ValueError(f"{args.cases.name}: {key!r}: {exc}") from exc
    audit["evidence"] = {row["query_id"]: row["expected"] for row in records["golden"]}
    for role in ("baseline", "candidate"):
        audit[role] = {}
        records[role] = run(getattr(args, role), cases, docs, revisions, audit[role])
    return {
        role: "".join(
            json.dumps(row, sort_keys=True) + "\n" for row in [dict(header, kind=role), *data]
        )
        for role, data in records.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("snapshot", "cases", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--inline-code", action="store_true", help="Map paired single backticks")
    parser.add_argument("--audit-only", action="store_true", help="Only inspect golden cases")
    args = parser.parse_args()
    if not args.audit_only and not (args.baseline and args.candidate):
        parser.error("conversion requires --baseline and --candidate")
    audit: Record = {"status": "rejected"}
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        try:
            files = convert(args, audit)
        except (ValueError, OSError) as exc:
            audit["error"] = str(exc)
            print(exc, file=sys.stderr)
        else:
            for role, data in files.items():
                (args.output / f"{role}.jsonl").write_bytes(data.encode("utf-8"))
            audit["status"] = "ok"
        (args.output / "mapping-audit.json").write_bytes(
            (json.dumps(audit, sort_keys=True, indent=2) + "\n").encode("utf-8")
        )
    except OSError as exc:
        parser.error(str(exc))
    return 0 if audit["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
