from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from recallfence.cli import app

runner = CliRunner()


@pytest.mark.parametrize("args", [[], ["--help"]])
def test_help(args: list[str]) -> None:
    result = runner.invoke(app, args, color=False)
    assert result.exit_code == 0
    assert "--version" in result.output
    assert "--help" in result.output


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"RecallFence {version('recallfence')}"


def test_unknown_option() -> None:
    result = runner.invoke(app, ["--unknown"])
    assert result.exit_code == 2
