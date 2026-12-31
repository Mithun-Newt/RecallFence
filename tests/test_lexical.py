import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Protocol, cast

from typer.testing import CliRunner

from recallfence.cli import app
from recallfence.jsonl import load_inputs


def test_lexical_export_and_gate(tmp_path: Path) -> None:
    example = Path(__file__).resolve().parents[1] / "examples" / "lexical"
    command = [sys.executable, "-I", "-S", str(example / "retrieve.py")]
    first = subprocess.check_output(command, cwd=tmp_path)
    assert first == subprocess.check_output(command, cwd=tmp_path)
    header, restore, reset = map(json.loads, first.splitlines())
    assert header["kind"] == "candidate"
    # One code point for the check mark, regardless of the encoded byte count.
    assert restore["results"] == [
        {"rank": 1, "document_id": "ops", "revision": "r1", "start": 20, "end": 57}
    ]
    assert reset["results"][0]["start"] == 13
    candidate = tmp_path / "candidate.jsonl"
    candidate.write_bytes(first)
    result = CliRunner().invoke(
        app,
        [
            "compare",
            "--golden",
            str(example / "golden.jsonl"),
            "--baseline",
            str(example / "baseline.jsonl"),
            "--candidate",
            str(candidate),
            "--policy",
            str(example / "policy.yaml"),
            "--format",
            "markdown",
        ],
    )
    assert result.exit_code == 0 and not result.stderr
    assert "K=5 | PASS" in result.stdout
    assert "| Recall | 1.0000 | 1.0000 | +0.0000 |" in result.stdout


class _LexicalExample(Protocol):
    DOCUMENTS: dict[str, tuple[str, str]]

    def retrieve(self, query: str) -> list[dict[str, str | int]]: ...


def test_lexical_tie_breaking_is_deterministic() -> None:
    example = Path(__file__).resolve().parents[1] / "examples" / "lexical" / "retrieve.py"
    spec = importlib.util.spec_from_file_location("lexical_retrieve", example)
    assert spec is not None and spec.loader is not None
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    module = cast(_LexicalExample, loaded)

    # Equal scores everywhere: each line matches "restore" and "build" once,
    # and "alpha" has two matching lines at different offsets. Insertion
    # order is deliberately not the expected ranked order.
    module.DOCUMENTS = {
        "beta": ("r1", "Restore the build."),
        "alpha": ("r2", "Restore the build.\nRestore the build again."),
    }

    first = module.retrieve("restore build")
    second = module.retrieve("restore build")

    assert first == second
    assert first == [
        {"rank": 1, "document_id": "alpha", "revision": "r2", "start": 0, "end": 18},
        {"rank": 2, "document_id": "alpha", "revision": "r2", "start": 19, "end": 43},
        {"rank": 3, "document_id": "beta", "revision": "r1", "start": 0, "end": 18},
    ]
    assert [row["rank"] for row in first] == [1, 2, 3]


def test_lexical_export_preserves_zero_hit_query(tmp_path: Path) -> None:
    example = Path(__file__).resolve().parents[1] / "examples" / "lexical"
    script = tmp_path / "retrieve.py"
    shutil.copyfile(example / "retrieve.py", script)
    golden = tmp_path / "golden.jsonl"
    baseline = tmp_path / "baseline.jsonl"
    for path in (golden, baseline):
        header, row, *_ = (example / path.name).read_text(encoding="utf-8").splitlines()
        record = json.loads(row)
        record["query_id"] = "no-overlap"
        if path == golden:
            record["query"] = "revert deployment"
        path.write_text(f"{header}\n{json.dumps(record)}\n", encoding="utf-8")

    output = subprocess.check_output([sys.executable, "-I", "-S", str(script)], cwd=tmp_path)
    _, result = output.splitlines()
    assert json.loads(result) == {"query_id": "no-overlap", "results": []}
    candidate = tmp_path / "candidate.jsonl"
    candidate.write_bytes(output)
    inputs = load_inputs(golden, baseline, candidate)
    assert inputs.candidate["no-overlap"].results == []
