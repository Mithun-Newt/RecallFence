import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from recallfence import cli

runner = CliRunner()
root = Path(__file__).parent / "fixtures"
demo = Path(cli.__file__).parent / "demo_data"


def args(folder: Path = root, candidate: str = "candidate") -> list[str]:
    return [
        "compare",
        "--golden",
        str(folder / "golden.jsonl"),
        "--baseline",
        str(folder / "baseline.jsonl"),
        "--candidate",
        str(folder / f"{candidate}.jsonl"),
    ]


def test_demo() -> None:
    result = runner.invoke(cli.app, ["demo"], color=False)
    assert result.exit_code == 1
    assert not result.stderr
    for part in (
        "Synthetic demo",
        "FAIL",
        "0.8750",
        "rollback",
        "CRITICAL",
        "max_critical_regressions",
    ):
        assert part in result.stdout


def test_hidden_critical(tmp_path: Path) -> None:
    command = [*args(demo), "--format", "json"]
    result = runner.invoke(cli.app, command)
    assert result.exit_code == 1
    assert result.stderr == ""
    assert result.stdout == runner.invoke(cli.app, command).stdout
    assert "instructions" not in result.stdout
    report = json.loads(result.stdout)
    assert report["schema_version"] == 1 and report["k"] == 5
    assert report["status"] == "FAIL"
    assert report["recall_delta"] == 0.375
    assert report["mrr_delta"] == 0.25
    assert report["critical_failures"] == ["rollback"]
    assert report["failed_checks"] == ["max_critical_regressions"]
    boundary, rollback, setup, _ = report["queries"]
    assert boundary["recall_delta"] == 0 and not boundary["lost"]
    assert rollback["lost"] == [dict(document_id="manual", revision="v1", start=20, end=30)]
    assert setup["recovered"][0]["start"] == 210
    path = tmp_path / "allow.yaml"
    path.write_text("version: 1\nmax_critical_regressions: 1")
    allowed = runner.invoke(cli.app, [*command, "--policy", str(path)])
    assert allowed.exit_code == 0
    passed = json.loads(allowed.stdout)
    assert passed["status"] == "PASS"
    assert passed["critical_failures"] == passed["regressions"] == ["rollback"]


def test_markdown_output(tmp_path: Path) -> None:
    path = tmp_path / "summary.md"
    result = runner.invoke(
        cli.app, [*args(), "--k", "2", "--format", "markdown", "--output", str(path)]
    )
    assert result.exit_code == 1
    assert result.stdout == result.stderr == ""
    report = path.read_text(encoding="utf-8")
    assert "## RecallFence | Comparison | K=2 | FAIL" in report
    assert "| Recall | 1.0000 | 0.6000 | -0.4000 |" in report
    assert "Failed checks: max_recall_drop, max_mrr_drop" in report
    assert "| overlap | Regression" in report
    assert "Find" not in report and "\x1b" not in report


def test_regressions_visible_on_pass(tmp_path: Path) -> None:
    policy = tmp_path / "policy.yaml"
    policy.write_text("version: 1\nmax_recall_drop: 0.4\nmax_mrr_drop: 0.5")
    result = runner.invoke(cli.app, [*args(), "--policy", str(policy)])
    assert result.exit_code == 0
    assert "PASS" in result.stdout and "overlap" in result.stdout
    assert "Regression" in result.stdout and "missing" in result.stdout


@pytest.mark.parametrize(
    "extra",
    [
        ["--k", "0"],
        ["--format", "pdf"],
        ["--k", "n"],
        ["--policy", "missing.yaml"],
        ["--output", "missing-dir/x"],
    ],
)
def test_invalid_options(extra: list[str]) -> None:
    result = runner.invoke(cli.app, [*args(), *extra])
    assert result.exit_code == 2
    assert result.stderr and not result.stdout


def test_invalid_files(tmp_path: Path) -> None:
    path = tmp_path / "bad"
    path.write_text("invalid")
    for command in [
        [*args(), "--policy", str(path)],
        [*args()[:-1], str(path)],
        [*args(), "--output", args()[2]],
    ]:
        result = runner.invoke(cli.app, [*command, "--format", "json"])
        assert result.exit_code == 2
        assert not result.stdout and result.stderr
    bad = runner.invoke(cli.app, args(candidate="incompatible"))
    assert bad.exit_code == 3 and "incompatible.jsonl:2" in bad.stderr
    path.write_text((root / "candidate.jsonl").read_text().replace('"v1"', '"v2"'))
    assert runner.invoke(cli.app, [*args()[:-1], str(path)]).exit_code == 3


def test_internal_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("private details")

    monkeypatch.setattr(cli, "compare", fail)
    result = runner.invoke(cli.app, [*args(), "--format", "json"])
    assert result.exit_code == 4 and not result.stdout
    assert "internal failure" in result.stderr and "private" not in result.stderr


def test_failed_replacement_preserves_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "existing.md"
    dest.write_text("previous report")

    def denied(self: Path, target: Path) -> None:
        raise PermissionError("report is locked")

    monkeypatch.setattr(Path, "replace", denied)
    result = runner.invoke(cli.app, [*args(), "--format", "markdown", "--output", str(dest)])
    assert result.exit_code == 2 and "locked" in result.stderr
    assert dest.read_text() == "previous report"
    assert list(tmp_path.iterdir()) == [dest]


def test_untrusted_identifiers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Disable renderer styling so any escape reaching stdout fails the test.
    monkeypatch.setenv("NO_COLOR", "1")
    value = "[bold]|<img>\n\x1b[31m"
    for name in ("baseline", "candidate", "golden"):
        path = root / f"{name}.jsonl"
        (tmp_path / path.name).write_text(
            path.read_text(encoding="utf-8").replace('"missing"', json.dumps(value)),
            encoding="utf-8",
        )
    output = runner.invoke(cli.app, [*args(tmp_path), "--format", "markdown"]).stdout
    assert "<img>" not in output and "[bold]" not in output
    assert "&#124;" in output and "\x1b" not in output
    terminal = runner.invoke(cli.app, args(tmp_path), color=False)
    assert terminal.exit_code == 1 and "\x1b" not in terminal.stdout
    raw = runner.invoke(cli.app, [*args(tmp_path), "--format", "json"])
    assert value in json.loads(raw.stdout)["regressions"]


def test_json_report_ignores_candidate_row_order(tmp_path: Path) -> None:
    header, *rows = (root / "candidate.jsonl").read_text(encoding="utf-8").splitlines()
    results = []
    for name, candidate_rows in (("original", rows), ("reordered", rows[::-1])):
        folder = tmp_path / name
        folder.mkdir()
        for fixture in ("golden.jsonl", "baseline.jsonl"):
            (folder / fixture).write_text(
                (root / fixture).read_text(encoding="utf-8"), encoding="utf-8"
            )
        (folder / "candidate.jsonl").write_text(
            "\n".join([header, *candidate_rows]) + "\n", encoding="utf-8"
        )
        results.append(runner.invoke(cli.app, [*args(folder), "--format", "json"]))
    original, reordered = results
    assert original.exit_code == reordered.exit_code
    assert original.stderr == reordered.stderr == ""
    assert original.stdout.encode() == reordered.stdout.encode()
