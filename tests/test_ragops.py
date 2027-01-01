import hashlib
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from recallfence.cli import app
from recallfence.jsonl import load_inputs

ROOT = Path(__file__).resolve().parents[1] / "examples" / "ragops"


@pytest.fixture
def files(tmp_path: Path) -> Path:
    return shutil.copytree(ROOT / "fixtures", tmp_path / "inputs")


def adapt(
    files: Path,
    name: str = "identical",
    cases: str = "cases",
    dest: str = "out",
    error: str = "",
    *,
    inline: bool = False,
) -> Path:
    out = files.parent / dest
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            str(ROOT / "adapter.py"),
            *(["--inline-code"] if inline else []),
            "--snapshot",
            str(files / "snapshot.json"),
            "--cases",
            str(files / f"{cases}.jsonl"),
            "--baseline",
            str(files / "baseline.jsonl"),
            "--candidate",
            str(files / f"{name}.jsonl"),
            "--output",
            str(out),
        ],
        cwd=files.parent,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == (2 if error else 0), proc.stderr
    assert not proc.stdout
    audit = json.loads((out / "mapping-audit.json").read_bytes())
    if error:
        assert error in proc.stderr and error in audit["error"]
        assert audit["status"] == "rejected" and not list(out.glob("*.jsonl"))
    else:
        assert not proc.stderr and audit["status"] == "ok"
    return out


@pytest.mark.parametrize("name", ["identical", "boundaries", "lost"])
def test_compare_examples(files: Path, name: str) -> None:
    out = adapt(files, name)
    paths = [out / f"{role}.jsonl" for role in ("golden", "baseline", "candidate")]
    data = load_inputs(*paths)
    assert data.metadata.source_revisions == {
        "manual": "sha256:"
        + hashlib.sha256(b"Rollback requires admin approval. Archive approval logs.").hexdigest()
    }
    result = CliRunner().invoke(
        app,
        [
            "compare",
            "--golden",
            str(paths[0]),
            "--baseline",
            str(paths[1]),
            "--candidate",
            str(paths[2]),
            "--k",
            "1",
            "--format",
            "json",
        ],
    )
    assert result.exit_code == (1 if name == "lost" else 0) and not result.stderr
    report = json.loads(result.stdout)
    q = report["queries"][0]
    assert q["baseline"]["covered_chars"] == 14
    if name == "lost":
        assert report["status"] == "FAIL"
        assert q["candidate"]["recall"] == 5 / 14 and q["candidate"]["mrr"] == 0
        assert [(s["start"], s["end"]) for s in q["lost"]] == [(23, 32)]
    else:
        assert report["status"] == "PASS"
        assert q["baseline"] == q["candidate"] and not q["lost"]


def test_correction_and_reproducibility(files: Path) -> None:
    first = adapt(files, "boundaries")
    second = adapt(files, "boundaries", dest="again")
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()
    audit = json.loads((first / "mapping-audit.json").read_bytes())
    assert audit["candidate"]["rollback"]["corrections"] == [
        dict(rank=1, document_id="manual", original=[17, 34], corrected=[18, 33])
    ]
    row = json.loads((first / "candidate.jsonl").read_bytes().splitlines()[1])
    assert [(r["rank"], r["start"], r["end"]) for r in row["results"]] == [(1, 18, 33), (2, 0, 23)]


def test_rejected_examples(files: Path) -> None:
    adapt(files, cases="ambiguous", error="ambiguous evidence")
    adapt(files, "wrong", dest="bad", error="incompatible source revisions")


@pytest.mark.parametrize(
    ("filename", "old", "new", "error"),
    [
        ("cases.jsonl", "admin approval", "Admin approval", "unmatched evidence"),
        ("cases.jsonl", '["admin approval"]', "[]", "unsupported case"),
        ("cases.jsonl", '"is_answerable":true', '"is_answerable":false', "unsupported case"),
        ("identical.jsonl", "Rollback requires", "Rollback  requires", "slice mismatch"),
        ("identical.jsonl", '"end_char":33', '"end_char":57', "invalid character offsets"),
        ("identical.jsonl", '"start_char":0', '"start_char":false', "invalid character offsets"),
        ("identical.jsonl", '"start_char":0', '"start_char":1', "slice mismatch"),
        (
            "identical.jsonl",
            '"start_char":0',
            '"revision":"wrong","start_char":0',
            "chunk revision",
        ),
        (
            "identical.jsonl",
            '"start_char":0',
            '"start_char":0,"start_char":0',
            "duplicate JSON key",
        ),
        ("identical.jsonl", '"manual"', '"other"', "unknown chunk document"),
        ("identical.jsonl", "retrieved_chunks", "no_data", "missing retrieved_chunks"),
        ("identical.jsonl", "What is", "What was", "invalid endpoint or query"),
        ("identical.json", "rollback", "unexpected", "one trace per golden query"),
        ("identical.json", "identical-01", "missing", "missing or unmapped"),
        ("snapshot.json", "Archive", "archive", "incompatible source revisions"),
    ],
)
def test_invalid_input(files: Path, filename: str, old: str, new: str, error: str) -> None:
    path = files / filename
    original = path.read_text(encoding="utf-8")
    assert old in original
    path.write_text(original.replace(old, new), encoding="utf-8")
    adapt(files, error=error)


def test_missing_duplicate_and_empty(files: Path) -> None:
    path = files / "identical.jsonl"
    trace = json.loads(path.read_bytes())
    path.write_bytes(b"")
    adapt(files, error="missing or unmapped")
    trace["retrieved_chunks"] = []
    line = json.dumps(trace) + "\n"
    path.write_bytes((line * 2).encode())
    adapt(files, dest="duplicate", error="duplicate trace_id")
    path.write_bytes(line.encode())
    out = adapt(files, dest="empty")
    row = json.loads((out / "candidate.jsonl").read_bytes().splitlines()[1])
    assert row == {"query_id": "rollback", "results": []}


def test_unicode_and_explicit_alignment(files: Path) -> None:
    source = "🌍é admin approval"
    digest = "sha256:" + hashlib.sha256(source.encode()).hexdigest()
    snapshot = files / "snapshot.json"
    data = json.loads(snapshot.read_bytes())
    data["documents"]["manual"] = source
    snapshot.write_bytes(json.dumps(data).encode())
    cases = files / "cases.jsonl"
    case = json.loads(cases.read_bytes())
    cases.write_bytes((json.dumps(case) + "\n" + json.dumps(dict(case, id="second"))).encode())
    for role in ("baseline", "identical"):
        sidecar = files / f"{role}.json"
        sidecar.write_bytes(
            json.dumps(
                dict(
                    source_revisions={"manual": digest},
                    trace_to_query={"a": "second", "b": "rollback"},
                )
            ).encode()
        )
        path = files / f"{role}.jsonl"
        trace = json.loads(path.read_bytes())
        trace["retrieved_chunks"] = [
            dict(document_id="manual", text=source, metadata=dict(start_char=0, end_char=17))
        ]
        lines = [
            json.dumps(dict(trace, trace_id="b")),
            json.dumps(dict(trace, trace_id="a", retrieved_chunks=[])),
        ]
        if role == "baseline":
            lines.reverse()
        path.write_bytes("\n".join(lines).encode())
    out = adapt(files)
    inputs = load_inputs(out / "golden.jsonl", out / "baseline.jsonl", out / "candidate.jsonl")
    assert inputs.golden["rollback"].expected[0].start == 3
    assert inputs.candidate == inputs.baseline
    assert not inputs.candidate["second"].results and inputs.candidate["rollback"].results


def audit_only(
    files: Path, source: str, refs: list[str], inline: bool = True
) -> list[dict[str, object]]:
    snapshot = files / "snapshot.json"
    data = json.loads(snapshot.read_bytes())
    data["documents"]["manual"] = source
    snapshot.write_bytes(json.dumps(data).encode())
    cases = files / "cases.jsonl"
    row = json.loads((ROOT / "fixtures/cases.jsonl").read_bytes())
    cases.write_bytes(
        "\n".join(
            json.dumps(dict(row, id=str(i), reference_contexts=[ref])) for i, ref in enumerate(refs)
        ).encode()
    )
    return audit_rows(files, inline, len(refs))


def audit_rows(files: Path, inline: bool, count: int) -> list[dict[str, object]]:
    snapshot = files / "snapshot.json"
    cases = files / "cases.jsonl"
    out = files.parent / ("inline" if inline else "strict")
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            str(ROOT / "adapter.py"),
            "--audit-only",
            *(["--inline-code"] if inline else []),
            "--snapshot",
            str(snapshot),
            "--cases",
            str(cases),
            "--output",
            str(out),
        ],
        check=True,
    )
    assert list(out.iterdir()) == [out / "mapping-audit.json"]
    report = json.loads((out / "mapping-audit.json").read_bytes())
    assert report["status"] == "ok" and sum(report["counts"].values()) == count
    assert report["method"] == ("inline-code" if inline else "strict")
    entries: list[dict[str, object]] = report["cases"]
    return entries


def test_audit_invalid_rows_and_duplicate_ids(files: Path) -> None:
    path = files / "cases.jsonl"
    row = path.read_bytes().strip()
    path.write_bytes(b"\n".join([row, b"{", row, b"{}", row.replace(b'"rollback"', b'"later"')]))
    entries = audit_rows(files, False, 5)
    assert [e["line"] for e in entries] == [1, 2, 3, 4, 5]
    assert entries[0]["reason"] == entries[2]["reason"] == "duplicate case ID"
    assert entries[1]["status"] == "unsupported" and entries[1]["reason"]
    assert entries[3]["status"] == "unsupported" and entries[3]["reason"] == "expected nonblank id"
    assert entries[4]["status"] == "supported" and entries[4]["query_id"] == "later"


def test_parse_translates_recursion_error() -> None:
    parse = runpy.run_path(str(ROOT / "adapter.py"))["parse"]
    error = RecursionError()
    with patch.object(json, "loads", side_effect=error):
        with pytest.raises(ValueError, match="^JSON nesting too deep$") as exc:
            parse(b"{}")
    assert exc.value.__cause__ is error


def test_audit_each_case(files: Path) -> None:
    source = "a `b` and a b, aaa. `unique`!"
    refs = ["a b", "aa", "missing", "unique!", "nique"]
    strict = audit_only(files, source, refs, False)
    assert strict[0]["status"] == "supported"
    assert strict[3]["status"] == "unsupported"
    entries = audit_only(files, source, refs)
    assert [e["status"] for e in entries] == [
        "ambiguous",
        "ambiguous",
        "unsupported",
        "supported",
        "supported",
    ]
    assert entries[0]["reason"] == "ambiguous evidence"
    assert entries[2]["reason"] == "unmatched evidence"


@pytest.mark.parametrize(
    "source",
    [
        "a `b",
        r"a \`b\`",
        "a ``b``",
        "```\na `b`\n```",
        "a ` b`",
        "a `b `",
        "a `b\nc`",
        "a `b``c`",
        "~~~\na `b`\n~~~",
    ],
)
def test_unsupported_syntax(files: Path, source: str) -> None:
    (entry,) = audit_only(files, source, ["a b"])
    assert entry["status"] == "unsupported" and "reason" in entry


def test_literal_backtick_requires_strict(files: Path) -> None:
    assert audit_only(files, "literal ` here", ["`"], False)[0]["status"] == "supported"
    assert audit_only(files, "use `x` here", ["`x`"])[0]["status"] == "unsupported"


def test_inline_coordinates(files: Path) -> None:
    source = "🌍 `cafe\u0301` + `alpha`!"
    rows = audit_only(
        files, source, ["fe\u0301 + alp", "cafe\u0301", "café", "🌍 cafe\u0301 + alpha!"]
    )
    assert rows[0]["delimiter_pairs"] == [[2, 8], [12, 18]]
    assert rows[0]["references"] == [
        dict(index=0, intervals=[[5, 8], [9, 12], [13, 16]], method="inline-code")
    ]
    assert rows[1]["references"] == [dict(index=0, intervals=[[3, 8]], method="exact")]
    assert rows[2]["status"] == "unsupported"
    assert rows[3]["references"] == [
        dict(index=0, intervals=[[0, 2], [3, 8], [9, 12], [13, 18], [19, 20]], method="inline-code")
    ]


@pytest.mark.parametrize("end", [16, 15])
def test_formatting_vs_content_loss(files: Path, end: int) -> None:
    source = "`admin`-`approval`"
    cases = files / "cases.jsonl"
    cases.write_bytes(cases.read_bytes().replace(b"admin approval", b"admin-approval"))
    snapshot = files / "snapshot.json"
    data = json.loads(snapshot.read_bytes())
    data["documents"]["manual"] = source
    snapshot.write_bytes(json.dumps(data).encode())
    for role, windows in [
        ("baseline", [(0, 7), (7, 8), (8, len(source))]),
        ("identical", [(1, 6), (7, 8), (9, end + 1)]),
    ]:
        sidecar = files / f"{role}.json"
        manifest = json.loads(sidecar.read_bytes())
        manifest["source_revisions"]["manual"] = (
            "sha256:" + hashlib.sha256(source.encode()).hexdigest()
        )
        sidecar.write_bytes(json.dumps(manifest).encode())
        path = files / f"{role}.jsonl"
        trace = json.loads(path.read_bytes())
        trace["retrieved_chunks"] = [
            dict(document_id="manual", text=source[a:b], metadata=dict(start_char=a, end_char=b))
            for a, b in windows
        ]
        path.write_bytes(json.dumps(trace).encode())
    adapt(files, dest="reject", error="unmatched evidence")
    out = adapt(files, inline=True)
    audit = json.loads((out / "mapping-audit.json").read_bytes())
    assert audit["mappings"]["rollback"]["delimiter_pairs"] == [[0, 6], [8, 17]]
    result = CliRunner().invoke(
        app,
        [
            "compare",
            "--golden",
            str(out / "golden.jsonl"),
            "--baseline",
            str(out / "baseline.jsonl"),
            "--candidate",
            str(out / "candidate.jsonl"),
            "--k",
            "3",
            "--format",
            "json",
        ],
    )
    assert result.exit_code == int(end == 15), result.stderr
    q = json.loads(result.stdout)["queries"][0]
    assert q["baseline"]["expected_chars"] == 14
    assert [(s["start"], s["end"]) for s in q["lost"]] == ([] if end == 16 else [(16, 17)])
