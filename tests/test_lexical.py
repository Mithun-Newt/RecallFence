import json
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from recallfence.cli import app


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
