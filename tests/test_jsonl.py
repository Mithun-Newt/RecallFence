import json
from pathlib import Path

import pytest

from recallfence.jsonl import InputError, load_inputs

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN, BASELINE, CANDIDATE = (
    FIXTURES / f"{name}.jsonl" for name in ("golden", "baseline", "candidate")
)


def test_scenarios() -> None:
    inputs = load_inputs(GOLDEN, BASELINE, CANDIDATE)
    assert inputs.golden.keys() == inputs.baseline.keys() == inputs.candidate.keys()
    source = "A🌍é中BCD"
    span = inputs.golden["success"].expected[0]
    assert source[span.start : span.end] == "🌍é中"
    assert inputs.golden["success"].query == "Find 🌍é中"
    assert inputs.baseline["success"] == inputs.candidate["success"]
    assert inputs.candidate["missing"].results[0].start == 5
    assert inputs.candidate["empty"].results == []
    assert inputs.candidate["changed"].results[0].start == 0
    assert [(r.start, r.end) for r in inputs.candidate["overlap"].results] == [(0, 3), (2, 5)]


def test_revision_conflict() -> None:
    with pytest.raises(InputError, match=r"incompatible.jsonl:2: .*revision.*r2.*r1"):
        load_inputs(GOLDEN, BASELINE, FIXTURES / "incompatible.jsonl")


@pytest.mark.parametrize("index", [0, 1, 2])
def test_duplicate_ids(tmp_path: Path, index: int) -> None:
    paths = [GOLDEN, BASELINE, CANDIDATE]
    lines = paths[index].read_bytes().splitlines()
    paths[index] = tmp_path / "duplicate.jsonl"
    paths[index].write_bytes(b"\n".join([*lines, lines[1]]))
    with pytest.raises(InputError, match="duplicate.jsonl:7: duplicate.*first on line 2"):
        load_inputs(*paths)


@pytest.mark.parametrize("index", [1, 2])
def test_query_alignment(tmp_path: Path, index: int) -> None:
    paths = [GOLDEN, BASELINE, CANDIDATE]
    lines = paths[index].read_bytes().splitlines()
    run = paths[index] = tmp_path / "run.jsonl"
    run.write_bytes(b"\r\n".join([lines[0], *reversed(lines[1:])]))
    load_inputs(*paths)
    run.write_bytes(b"\n".join(lines[:-1]))
    with pytest.raises(InputError, match="run.jsonl:6: missing query ID 'empty'"):
        load_inputs(*paths)
    run.write_bytes(b"\n".join(lines).replace(b'"empty"', b'"unknown"'))
    with pytest.raises(InputError, match="run.jsonl:6: unexpected query ID 'unknown'"):
        load_inputs(*paths)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", "baseline"),
        ("schema_version", "2"),
        ("schema_version", 1),
        ("dataset_id", "other"),
        ("dataset_version", "v2"),
        ("source_revisions", {"guide": "r2"}),
        ("source_revisions", {}),
        ("source_revisions", {"guide": "r1", "other": "r1"}),
        ("source_revisions", {"guide": " "}),
        ("unexpected", 0),
    ],
)
def test_header(tmp_path: Path, field: str, value: object) -> None:
    lines = CANDIDATE.read_bytes().splitlines()
    lines[0] = json.dumps({**json.loads(lines[0]), field: value}).encode()
    path = tmp_path / "bad.jsonl"
    path.write_bytes(b"\n".join(lines))
    with pytest.raises(InputError, match=f"bad.jsonl:1: {field}"):
        load_inputs(GOLDEN, BASELINE, path)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "Expecting value"),
        (b"{", "Expecting property"),
        (b"\xff", "utf-8"),
        (b'{"query_id":"q","query_id":"q"}', "duplicate JSON key"),
        (b'{"query_id":"q"}', "results"),
        (b'{"query_id":"q","results":null}', "results"),
        (b'{"query_id":"q","results":[{}]}', "results.0.document_id"),
    ],
)
def test_bad_line(tmp_path: Path, raw: bytes, message: str) -> None:
    lines = BASELINE.read_bytes().splitlines()
    lines[2] = raw
    path = tmp_path / "bad.jsonl"
    path.write_bytes(b"\n".join(lines))
    with pytest.raises(InputError, match=f"bad.jsonl:3: .*{message}"):
        load_inputs(GOLDEN, path, CANDIDATE)


def test_golden_validation(tmp_path: Path) -> None:
    path = tmp_path / "gold.jsonl"
    path.write_bytes(b"")
    with pytest.raises(InputError, match="gold.jsonl:1:"):
        load_inputs(path, BASELINE, CANDIDATE)
    header, row, *_ = GOLDEN.read_bytes().splitlines()
    path.write_bytes(header)
    with pytest.raises(InputError, match="gold.jsonl:2: expected"):
        load_inputs(path, BASELINE, CANDIDATE)
    path.write_bytes(header + b"\n" + row.replace(b"guide", b"unknown"))
    with pytest.raises(InputError, match="gold.jsonl:2: undeclared document 'unknown'"):
        load_inputs(path, BASELINE, CANDIDATE)
